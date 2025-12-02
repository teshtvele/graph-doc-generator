"""
Веб-интерфейс для визуализации структуры юридических документов
Использует Flask + Dedoc + D3.js для интерактивной визуализации
"""

from flask import Flask, render_template, jsonify, request, send_from_directory
import json
import os
import tempfile
import requests
import uuid
from werkzeug.utils import secure_filename
from lexical_graph import LexicalGraphBuilder

# Загружаем переменные окружения для NVIDIA API
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# Конфигурация для Dedoc
DEDOC_URL = "http://localhost:1231"  # URL контейнера Dedoc
ALLOWED_EXTENSIONS = {'pdf', 'docx', 'doc', 'txt', 'rtf', 'odt'}
MAX_FILE_SIZE = 16 * 1024 * 1024  # 16MB

# Настройки NVIDIA API из переменных окружения (обязательно в .env файле)
NVIDIA_API_KEY = os.getenv('NVIDIA_API_KEY')
if not NVIDIA_API_KEY:
    print("ВНИМАНИЕ: NVIDIA_API_KEY не найден в переменных окружения!")
    print("Добавьте ключ в .env файл: NVIDIA_API_KEY=your_key_here")

NVIDIA_MODEL = os.getenv('NVIDIA_DEFAULT_MODEL', 'baai/bge-m3')
SEMANTIC_THRESHOLD = float(os.getenv('SEMANTIC_THRESHOLD', '0.8'))
SEMANTIC_PERCENTILE = int(os.getenv('SEMANTIC_PERCENTILE', '95'))
MAX_SEMANTIC_LINKS = int(os.getenv('MAX_SEMANTIC_LINKS', '30'))
BATCH_SIZE = int(os.getenv('BATCH_SIZE', '4'))

def allowed_file(filename):
    """Проверка допустимого расширения файла"""
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

app = Flask(__name__)

graph_builder = None
graph_data = None

@app.route('/')
def index():
    """Главная страница"""
    return render_template('index.html')

@app.route('/api/upload_document', methods=['POST'])
def upload_document():
    """Загрузка и анализ документа через форму"""
    global graph_builder, graph_data
    
    try:
        # Проверяем наличие файла в запросе
        if 'file' not in request.files:
            return jsonify({'error': 'Файл не выбран'}), 400
        
        file = request.files['file']
        
        # Проверяем что файл выбран
        if file.filename == '':
            return jsonify({'error': 'Файл не выбран'}), 400
        
        # Проверяем размер файла
        if file.content_length and file.content_length > MAX_FILE_SIZE:
            return jsonify({'error': 'Размер файла превышает 16MB'}), 400
        
        # Создаем временный экземпляр для проверки файла
        temp_builder = LexicalGraphBuilder()
        
        # Проверяем расширение файла по оригинальному имени
        if not temp_builder.allowed_file(file.filename):
            return jsonify({'error': f'Поддерживаются только файлы: {", ".join(temp_builder.allowed_extensions)}'}), 400
        
        # Сохраняем файл во временную папку
        temp_dir = tempfile.mkdtemp()
        
        # Получаем расширение из оригинального файла
        file_extension = file.filename.rsplit('.', 1)[1].lower() if '.' in file.filename else 'tmp'
        temp_filename = f"uploaded_document.{file_extension}"
        temp_file_path = os.path.join(temp_dir, temp_filename)
        file.save(temp_file_path)
        
        try:
            # Инициализируем граф
            graph_builder = LexicalGraphBuilder()
            
            # Настраиваем семантический анализ с NVIDIA API
            graph_builder.set_semantic_settings(
                use_nvidia=True,
                model_name=NVIDIA_MODEL,
                threshold=SEMANTIC_THRESHOLD,
                percentile=SEMANTIC_PERCENTILE,
                max_links=MAX_SEMANTIC_LINKS
            )
            
            # Используем новый унифицированный метод парсинга
            graph, processing_info = graph_builder.build_graph_from_file(temp_file_path)
            
            # Подготавливаем данные для веб-визуализации
            graph_data = prepare_graph_data()
            
            # Сохраняем граф в JSON файлы
            saved_files = save_graph_to_files(file.filename)
            
            # Генерируем динамические фильтры уровней
            level_filters = generate_dynamic_level_filters(graph_builder)
            
            return jsonify({
                'success': True,
                'filename': file.filename, 
                'processing_method': processing_info['processing_method'],
                'stats': {
                    'total_sections': len(graph_builder.nodes),
                    'levels': sorted(set(node.level for node in graph_builder.nodes.values())),
                    'nodes': len(graph_data['nodes']),
                    'edges': len(graph_data['edges'])
                },
                'level_filters': level_filters,
                'saved_files': saved_files,
                'dedoc_available': processing_info['dedoc_available'],
                'processing_details': processing_info
            })
            
        finally:
            # Удаляем временный файл
            try:
                os.remove(temp_file_path)
                os.rmdir(temp_dir)
            except:
                pass
                
    except Exception as e:
        return jsonify({'error': f'Ошибка при обработке файла: {str(e)}'}), 500

@app.route('/api/graph_data')
def get_graph_data():
    """Получение данных графа для визуализации с простой фильтрацией по уровням"""
    if graph_data is None:
        return jsonify({'error': 'Документ не загружен'}), 400
    
    level_filter = request.args.get('level', 'all')
    
    # Все узлы и связи
    if level_filter == 'all':
        return jsonify(graph_data)
    
    # Обработка фильтров по одному уровню (level1, level2, level3, ...)
    if level_filter.startswith('level') and level_filter[5:].isdigit():
        target_level = int(level_filter[5:])
        filtered_data = {
            'nodes': [n for n in graph_data['nodes'] if n['level'] == target_level],
            'edges': []
        }
        node_ids = set(n['id'] for n in filtered_data['nodes'])
        filtered_data['edges'] = [e for e in graph_data['edges'] 
                                 if e['source'] in node_ids and e['target'] in node_ids]
        return jsonify(filtered_data)
    
    # Обработка комбинированных фильтров (levels1-2, levels1-3, ...)
    if level_filter.startswith('levels1-') and level_filter[8:].isdigit():
        max_level = int(level_filter[8:])
        filtered_data = {
            'nodes': [n for n in graph_data['nodes'] if n['level'] <= max_level],
            'edges': []
        }
        node_ids = set(n['id'] for n in filtered_data['nodes'])
        filtered_data['edges'] = [e for e in graph_data['edges'] 
                                 if e['source'] in node_ids and e['target'] in node_ids]
        return jsonify(filtered_data)
    
    # Устаревшие фильтры для совместимости  
    elif level_filter == 'chapters':
        # Только первый уровень (главы)
        filtered_data = {
            'nodes': [n for n in graph_data['nodes'] if n['level'] == 1],
            'edges': []
        }
        node_ids = set(n['id'] for n in filtered_data['nodes'])
        filtered_data['edges'] = [e for e in graph_data['edges'] 
                                 if e['source'] in node_ids and e['target'] in node_ids]
        return jsonify(filtered_data)
    
    elif level_filter == 'main':
        # Уровни 1-2 (главы и подглавы)
        filtered_data = {
            'nodes': [n for n in graph_data['nodes'] if n['level'] <= 2],
            'edges': []
        }
        node_ids = set(n['id'] for n in filtered_data['nodes'])
        filtered_data['edges'] = [e for e in graph_data['edges'] 
                                 if e['source'] in node_ids and e['target'] in node_ids]
        return jsonify(filtered_data)
    
    elif level_filter == 'detailed':
        # Уровни 1-3 или все если документ небольшой
        max_level = 3 if len(graph_data['nodes']) > 150 else 10
        filtered_data = {
            'nodes': [n for n in graph_data['nodes'] if n['level'] <= max_level],
            'edges': []
        }
        node_ids = set(n['id'] for n in filtered_data['nodes'])
        filtered_data['edges'] = [e for e in graph_data['edges'] 
                                 if e['source'] in node_ids and e['target'] in node_ids]
        return jsonify(filtered_data)
    
    else:
        return jsonify(graph_data)

@app.route('/api/section/<section_id>')
def get_section_info(section_id):
    """Получение детальной информации о разделе"""
    if graph_builder is None:
        return jsonify({'error': 'Документ не загружен'}), 400
    
    section_data = graph_builder.get_section_as_json(section_id)
    if section_data:
        return jsonify(section_data)
    else:
        return jsonify({'error': 'Раздел не найден'}), 404


@app.route('/api/references/<section_id>')
def get_section_references(section_id):
    """Получение связей раздела"""
    if graph_builder is None:
        return jsonify({'error': 'Документ не загружен'}), 400
    
    if section_id not in graph_builder.nodes:
        return jsonify({'error': 'Раздел не найден'}), 404
    
    # Исходящие ссылки
    references_out = [target for target in graph_builder.graph.successors(section_id) 
                     if graph_builder.graph[section_id][target].get('relation_type') == 'reference']
    
    # Входящие ссылки
    references_in = [source for source in graph_builder.graph.predecessors(section_id) 
                    if graph_builder.graph[source][section_id].get('relation_type') == 'reference']
    
    # Дочерние разделы
    children = [target for target in graph_builder.graph.successors(section_id) 
               if graph_builder.graph[section_id][target].get('relation_type') == 'hierarchy']
    
    # Родительский раздел
    parents = [source for source in graph_builder.graph.predecessors(section_id) 
              if graph_builder.graph[source][section_id].get('relation_type') == 'hierarchy']
    
    return jsonify({
        'section_id': section_id,
        'references_out': [{'id': ref, 'title': graph_builder.nodes[ref].title} for ref in references_out if ref in graph_builder.nodes],
        'references_in': [{'id': ref, 'title': graph_builder.nodes[ref].title} for ref in references_in if ref in graph_builder.nodes],
        'children': [{'id': child, 'title': graph_builder.nodes[child].title} for child in children if child in graph_builder.nodes],
        'parents': [{'id': parent, 'title': graph_builder.nodes[parent].title} for parent in parents if parent in graph_builder.nodes]
    })

@app.route('/api/semantic_settings', methods=['GET', 'POST'])
def semantic_settings():
    """API для управления настройками семантического анализа"""
    global graph_builder
    
    if request.method == 'GET':
        # Возвращаем текущие настройки
        if graph_builder:
            return jsonify({
                'use_nvidia': graph_builder.use_nvidia_api,
                'model': graph_builder.nvidia_embedder.model_name if graph_builder.nvidia_embedder else NVIDIA_MODEL,
                'threshold': graph_builder.semantic_threshold,
                'percentile': graph_builder.semantic_percentile,
                'max_links': graph_builder.max_semantic_links,
                'available_models': graph_builder.get_available_models() if graph_builder else {}
            })
        else:
            return jsonify({
                'use_nvidia': True,
                'model': NVIDIA_MODEL,
                'threshold': SEMANTIC_THRESHOLD,
                'percentile': SEMANTIC_PERCENTILE,
                'max_links': MAX_SEMANTIC_LINKS,
                'available_models': {
                    "baai/bge-m3": "BGE M3 - многоязычная модель",
                    "nvidia/nv-embedqa-mistral-7b-v2": "NVIDIA EmbedQA Mistral 7B v2",
                    "nvidia/llama-3_2-nemoretriever-1b-vlm-embed-v1": "Llama 3.2 NemoRetriever 1B"
                }
            })
    
    elif request.method == 'POST':
        # Обновляем настройки
        if not graph_builder:
            return jsonify({'success': False, 'error': 'Граф не загружен'})
        
        data = request.get_json()
        
        try:
            # Обновляем настройки семантического анализа
            graph_builder.set_semantic_settings(
                use_nvidia=data.get('use_nvidia', True),
                model_name=data.get('model', NVIDIA_MODEL),
                threshold=float(data.get('threshold', SEMANTIC_THRESHOLD)),
                percentile=int(data.get('percentile', SEMANTIC_PERCENTILE)),
                max_links=int(data.get('max_links', MAX_SEMANTIC_LINKS))
            )
            
            return jsonify({'success': True, 'message': 'Настройки обновлены'})
            
        except Exception as e:
            return jsonify({'success': False, 'error': str(e)})

@app.route('/api/reanalyze_semantic', methods=['POST'])
def reanalyze_semantic():
    """API для пересчета семантических связей с новыми настройками"""
    global graph_builder, graph_data
    
    if not graph_builder:
        return jsonify({'success': False, 'error': 'Граф не загружен'})
    
    try:
        # Пересчитываем семантические связи
        semantic_links = graph_builder.find_semantic_links(graph_builder.nodes)
        
        # Обновляем данные графа
        graph_data = prepare_graph_data()
        
        return jsonify({
            'success': True, 
            'message': f'Найдено {len(semantic_links)} семантических связей',
            'stats': {
                'semantic_links': len(semantic_links),
                'total_nodes': len(graph_builder.nodes),
                'total_edges': len(graph_data['edges'])
            }
        })
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

def prepare_graph_data():
    """Подготовка данных графа для визуализации"""
    if graph_builder is None:
        return None
    
    nodes = []
    edges = []
    
    # Подготавливаем узлы
    for section_id, node in graph_builder.nodes.items():
        nodes.append({
            'id': section_id,
            'title': node.title,
            'level': node.level,
            'weight': node.weight,
            'text_length': len(node.text),
            'has_children': len([child for child in graph_builder.graph.successors(section_id) 
                               if graph_builder.graph[section_id][child].get('relation_type') == 'hierarchy']) > 0
        })
    
    # Подготавливаем связи
    for source, target, data in graph_builder.graph.edges(data=True):
        edge_data = {
            'source': source,
            'target': target,
            'type': data.get('relation_type', 'unknown')
        }
        
        # Добавляем информацию о семантической близости
        if data.get('relation_type') == 'semantic':
            edge_data['similarity'] = round(float(data.get('similarity', 0)), 3)
            
        edges.append(edge_data)
    
    return {'nodes': nodes, 'edges': edges}

def save_graph_to_files(original_filename):
    """Сохранение компактного JSON для LLM"""
    global graph_builder
    
    if not graph_builder:
        return []
    
    saved_files = []
    
    try:
        name_without_ext = os.path.splitext(original_filename)[0]
        json_filename = f"{name_without_ext}_structure.json"
        
        # Построение графа
        compact_data = graph_builder.export_compact_structure(
            output_file=json_filename,
            include_content=False 
        )
        
        saved_files.append({
            'name': json_filename,
            'size': os.path.getsize(json_filename),
            'description': 'Компактный граф структуры документа'
        })
        
        print(f"Граф сохранен: {len(compact_data.get('sections', []))} разделов в {json_filename}")
        
        return saved_files
        
    except Exception as e:
        print(f"Ошибка при сохранении файлов: {e}")
        return saved_files

def generate_dynamic_level_filters(graph_builder):
    """Генерация простых фильтров по уровням (1, 2, 3, ... до макс.глубины)"""
    if not graph_builder:
        return []
    
    # Если передан словарь с данными графа, обрабатываем его
    if isinstance(graph_builder, dict):
        if 'nodes' not in graph_builder or not graph_builder['nodes']:
            return []
        levels = sorted(set(node['level'] for node in graph_builder['nodes'] if 'level' in node))
    else:
        # Если передан объект LexicalGraphBuilder
        if not graph_builder.nodes:
            return []
        levels = sorted(set(node.level for node in graph_builder.nodes.values()))
    
    max_level = max(levels) if levels else 1
    
    filters = []
    
    # Фильтр "Все уровни"
    filters.append({
        'value': 'all',
        'label': 'Все уровни',
        'description': 'Показать всю структуру документа'
    })
    
    # Фильтры для каждого уровня от 1 до максимального
    for level in range(1, max_level + 1):
        filters.append({
            'value': f'level{level}',
            'label': f'Уровень {level}',
            'description': f'Показать разделы {level} уровня'
        })
    
    # Комбинированные фильтры (1-2, 1-3, etc.)
    if max_level >= 2:
        for end_level in range(2, max_level + 1):
            filters.append({
                'value': f'levels1-{end_level}',
                'label': f'Уровни 1-{end_level}',
                'description': f'Показать разделы с 1 по {end_level} уровень'
            })
    
    return filters

if __name__ == '__main__':
    # Создаем папку для шаблонов
    os.makedirs('templates', exist_ok=True)
    os.makedirs('static', exist_ok=True)
    
    temp_builder = LexicalGraphBuilder()
    if temp_builder.check_dedoc_availability():
        print("Dedoc API доступен на http://localhost:1231")
    else:
        print("Dedoc API недоступен. Будут использованы локальные методы.")
        print("Для полной функциональности запустите: docker run -p 1231:1231 dedoc")
    
    app.run(debug=True, host='0.0.0.0', port=5000)
