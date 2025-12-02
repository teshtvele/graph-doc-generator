"""
Legal Document Structure Parser
Модуль для построения лексического графа документов
"""

from dataclasses import dataclass
from typing import Dict, List, Optional, Set
import re
import networkx as nx
import requests
import tempfile
import os
from docx import Document

# Sentence Transformers для семантического анализа
try:
    from sentence_transformers import SentenceTransformer
    import numpy as np
    from sklearn.metrics.pairwise import cosine_similarity
    SENTENCE_TRANSFORMERS_AVAILABLE = True
except ImportError:
    SENTENCE_TRANSFORMERS_AVAILABLE = False


@dataclass
class DocumentNode:
    """Узел лексического графа документа"""
    id: str
    title: str
    text: str
    weight: int  # длина текста в символах
    children: List[str]
    parent: Optional[str] = None
    level: int = 0
    
    def __post_init__(self):
        if self.weight == 0:
            self.weight = len(self.text)


class LexicalGraphBuilder:
    """Класс для построения лексического графа документа"""
    
    def __init__(self):
        self.graph = nx.DiGraph()
        self.nodes: Dict[str, DocumentNode] = {}
        # Отступы в начале строки
        self.section_pattern = re.compile(r'^\s*(\d+(?:\.\d+)*)\.\s*(.*?)$', re.MULTILINE)
        
        # Настройки для Dedoc API
        self.dedoc_url = "http://localhost:1231"
        
        # Поддерживаемые расширения файлов
        self.allowed_extensions = {'pdf', 'docx', 'doc', 'txt'}
        
        # Настройки семантического анализа
        self.semantic_model = None
        self.semantic_threshold = 0.85  # Порог схожести для создания связей
        self.enable_semantic_links = True
        self._semantic_model_loaded = False


    def _ensure_semantic_model_loaded(self):
        """Загрузка семантической модели"""
        if not self.enable_semantic_links or not SENTENCE_TRANSFORMERS_AVAILABLE:
            return False
            
        if self._semantic_model_loaded and self.semantic_model is not None:
            return True
            
        try:
            print("Загружаем семантическую модель...")
            self.semantic_model = SentenceTransformer('paraphrase-multilingual-MiniLM-L12-v2')
            self._semantic_model_loaded = True
            print("Семантическая модель загружена успешно")
            return True
        except Exception as e:
            print(f"Не удалось загрузить семантическую модель: {e}")
            self.enable_semantic_links = False
            self._semantic_model_loaded = False
            return False
        
    def parse_docx(self, file_path: str) -> str:
        """Извлечение текста из DOCX файла"""
        doc = Document(file_path)
        full_text = []
        
        for paragraph in doc.paragraphs:
            if paragraph.text.strip():
                full_text.append(paragraph.text.strip())
                
        return '\n'.join(full_text)
    
    def check_dedoc_availability(self) -> bool:
        """Проверка доступности Dedoc API"""
        try:
            response = requests.get(f"{self.dedoc_url}/", timeout=3)
            return response.status_code == 200
        except:
            return False
    
    def allowed_file(self, filename: str) -> bool:
        """Проверка допустимого расширения файла"""
        if not filename or not isinstance(filename, str):
            return False
            
        if '.' not in filename:
            return False
            
        # Извлекаем расширение
        extension = filename.rsplit('.', 1)[1].lower()
        return extension in self.allowed_extensions
    
    def parse_with_dedoc(self, file_path: str) -> str:
        """Парсинг документа через Dedoc API"""
        try:
            with open(file_path, 'rb') as file:
                files = {'file': (os.path.basename(file_path), file, 'application/octet-stream')}
                data = {
                    'return_format': 'json',
                    'structure_type': 'tree',
                    'pdf_with_text_layer': 'true',
                    'language': 'ru'
                }
                
                response = requests.post(f"{self.dedoc_url}/upload", files=files, data=data, timeout=60)
                
                if response.status_code == 200:
                    result = response.json()
                    return self._extract_structured_text_from_dedoc(result)
                else:
                    raise Exception(f"Dedoc API вернул ошибку: {response.status_code}")
                    
        except requests.exceptions.ConnectionError:
            raise Exception("Не удается подключиться к Dedoc. Убедитесь, что контейнер запущен на localhost:1231")
        except Exception as e:
            raise Exception(f"Ошибка при обработке через Dedoc: {str(e)}")

    def _extract_structured_text_from_dedoc(self, dedoc_response) -> str:
        """Извлечение текста из ответа Dedoc с рекурсивным поиском"""
        if not dedoc_response:
            raise Exception("Пустой ответ от Dedoc")
        
        text_lines = []
        
        def extract_text_recursive(obj, depth=0):
            """Рекурсивно извлекает весь текст из структуры"""
            if isinstance(obj, dict):
                # Извлекаем текст из текущего узла
                text = obj.get('text', '').strip()
                if text and text not in ['node_id', 'text', 'annotations', 'metadata', 'subparagraphs']:
                    # Проверяем, что это не техническое поле
                    if len(text) > 3 and not text.isdigit():  # Исключаем короткие и числовые значения
                        text_lines.append(text)
                
                # Рекурсивно обрабатываем все поля
                for key, value in obj.items():
                    if key not in ['node_id', 'annotations', 'metadata'] and value:
                        extract_text_recursive(value, depth + 1)
                        
            elif isinstance(obj, list):
                for item in obj:
                    extract_text_recursive(item, depth + 1)
        
        # Начинаем извлечение с корня
        extract_text_recursive(dedoc_response)
        
        if not text_lines:
            # Если ничего не найдено, попробуем альтернативные поля
            if isinstance(dedoc_response, dict):
                for alt_key in ['document', 'tree', 'structure', 'paragraphs', 'content']:
                    if alt_key in dedoc_response:
                        extract_text_recursive(dedoc_response[alt_key])
                        if text_lines:
                            break
        
        if not text_lines:
            raise Exception("Не удалось извлечь текст из ответа Dedoc")
        
        return '\n'.join(text_lines)

    def parse_with_local_methods(self, file_path: str) -> str:
        """Fallback метод для локальной обработки файлов"""
        file_ext = file_path.lower().split('.')[-1]
        
        if file_ext == 'docx':
            # Используем встроенный парсер DOCX
            doc = Document(file_path)
            text_parts = []
            for paragraph in doc.paragraphs:
                if paragraph.text.strip():
                    text_parts.append(paragraph.text.strip())
            return '\n'.join(text_parts)
        
        elif file_ext == 'txt':
            # Читаем как обычный текст
            with open(file_path, 'r', encoding='utf-8') as f:
                return f.read()
        
        else:
            # Для остальных форматов возвращаем заглушку
            filename = os.path.basename(file_path)
            return f"""Документ: {filename}

Для полноценной обработки {file_ext.upper()} файлов требуется Dedoc.
Запустите Dedoc контейнер: docker run -p 1231:1231 dedoc
"""
    
    def extract_document_structure(self, text: str) -> Dict[str, DocumentNode]:
        """Извлечение структуры документа из текста"""
        lines = text.split('\n')
        current_section = None
        current_content = []
        sections = {}
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
                
            # Проверяем, является ли строка заголовком раздела
            match = self.section_pattern.match(line)
            if match:
                # Сохраняем предыдущий раздел
                if current_section:
                    content_text = '\n'.join(current_content)
                    
                    # Добавляем остаток заголовка к тексту если он есть
                    if current_section.get('title_remainder'):
                        if content_text:
                            content_text = current_section['title_remainder'] + '\n' + content_text
                        else:
                            content_text = current_section['title_remainder']
                    
                    sections[current_section['id']] = DocumentNode(
                        id=current_section['id'],
                        title=current_section['title'],
                        text=content_text,
                        weight=len(current_section['title']) + len(content_text),  # Заголовок + текст
                        children=[],
                        level=current_section['level']
                    )
                
                # Начинаем новый раздел
                section_id = match.group(1)
                full_title = match.group(2).strip()
                level = len(section_id.split('.'))
                
                # Более консервативная логика определения заголовка
                # Заголовок должен быть коротким и не содержать описательного текста
                
                # Ключевые слова, которые указывают на содержимое, а не заголовок
                content_indicators = ['в соответствии', 'поставщик обязуется', 'заказчик обязует', 
                                    'составляет', 'включает в себя', 'определяется', 'устанавливается',
                                    'осуществляется', 'выполняется', 'предусматривает', 'после освоения',
                                    'в случае', 'при условии', 'настоящим договором', 'настоящего договора',
                                    'обязан', 'обязанности', 'права', 'ответственность']
                
                # Строгие условия для заголовка:
                # 1. Длина до 50 символов
                # 2. Не содержит описательных слов
                # 3. Не заканчивается точкой (если длиннее 20 символов)
                # 4. Не содержит глаголы в личных формах
                
                is_short = len(full_title) <= 50
                has_content_words = any(word in full_title.lower() for word in content_indicators)
                ends_with_period = full_title.endswith('.') and len(full_title) > 20
                
                # Проверяем на наличие глаголов в личной форме (простая эвристика)
                verb_endings = ['ется', 'тся', 'ует', 'ают', 'ает', 'еет', 'ит', 'ат', 'ят', 'ют']
                has_verbs = any(full_title.lower().find(ending) > 0 for ending in verb_endings)
                
                # Заголовок только если все условия выполнены
                is_title = (is_short and not has_content_words and not ends_with_period and not has_verbs)
                
                if is_title:
                    # Это заголовок
                    section_title = full_title
                    title_remainder = ""
                else:
                    # Это содержимое, используем стандартный заголовок
                    section_title = f"Раздел {section_id}"
                    title_remainder = full_title
                
                current_section = {
                    'id': section_id,
                    'title': section_title,
                    'level': level,
                    'title_remainder': title_remainder
                }
                current_content = []
            else:
                # Добавляем содержимое к текущему разделу
                if current_section:
                    current_content.append(line)
        
        # Сохраняем последний раздел
        if current_section:
            content_text = '\n'.join(current_content)
            
            # Добавляем остаток заголовка к тексту если он есть
            if current_section.get('title_remainder'):
                if content_text:
                    content_text = current_section['title_remainder'] + '\n' + content_text
                else:
                    content_text = current_section['title_remainder']
            
            sections[current_section['id']] = DocumentNode(
                id=current_section['id'],
                title=current_section['title'],
                text=content_text,
                weight=len(current_section['title']) + len(content_text),  # Заголовок + текст
                children=[],
                level=current_section['level']
            )
            
        return sections
    
    def build_hierarchy(self, sections: Dict[str, DocumentNode]) -> None:
        """Построение иерархических связей между разделами"""
        # Сортируем разделы по уровню вложенности
        sorted_sections = sorted(sections.items(), key=lambda x: (x[1].level, x[0]))
        
        for section_id, section in sorted_sections:
            # Ищем родительский раздел
            parent_id = self._find_parent_section(section_id, sections)
            if parent_id:
                section.parent = parent_id
                sections[parent_id].children.append(section_id)
                
            # Добавляем узел в граф
            self.graph.add_node(section_id, **section.__dict__)
            
            # Добавляем ребро к родителю
            if parent_id:
                self.graph.add_edge(parent_id, section_id, relation_type='hierarchy')
                
        self.nodes = sections
    
    def _find_parent_section(self, section_id: str, sections: Dict[str, DocumentNode]) -> Optional[str]:
        """Поиск родительского раздела"""
        id_parts = section_id.split('.')
        
        # Ищем родителя на уровень выше
        for i in range(len(id_parts) - 1, 0, -1):
            potential_parent = '.'.join(id_parts[:i])
            if potential_parent in sections:
                return potential_parent
                
        return None
    
    def find_cross_references(self, text: str) -> Set[str]:
        """Поиск перекрестных ссылок в тексте с более точными паттернами"""
        # Более специфичные паттерны, которые явно указывают на ссылки
        ref_patterns = [
            r'(?:см\.?\s*|смотри\s+)?пункт[а-яё]*\s+(\d+(?:\.\d+)*)',
            r'в\s*соответствии\s*с\s*(?:пункт[а-яё]*|разделом|главой)\s+(\d+(?:\.\d+)*)',
            r'согласно\s*(?:пункт[а-яё]*|разделу|главе)\s+(\d+(?:\.\d+)*)',
            r'как\s*(?:указано|предусмотрено)\s*в\s*(?:пункт[а-яё]*|разделе)\s+(\d+(?:\.\d+)*)',
            r'в\s*(?:пункт[а-яё]*|разделе|главе)\s+(\d+(?:\.\d+)*)',
            r'п\.?\s*(\d+(?:\.\d+)*)',
            r'пп\.?\s*(\d+(?:\.\d+)*)',  # подпункт
            r'раздел[а-яё]*\s+(\d+(?:\.\d+)*)',
            r'глав[а-яёы]*\s+(\d+(?:\.\d+)*)',
            r'стать[я-яёи]*\s+(\d+(?:\.\d+)*)',
            r'ст\.?\s*(\d+(?:\.\d+)*)',
            r'приложени[я-яёе]+\s*№?\s*(\d+)',
        ]
        
        references = set()
        text_lower = text.lower()
        
        for pattern in ref_patterns:
            matches = re.findall(pattern, text_lower, re.IGNORECASE)
            # Фильтруем слишком длинные номера (вероятно, не номера разделов)
            filtered_matches = [match for match in matches if len(match.split('.')) <= 4]
            references.update(filtered_matches)
            
        return references
    
    def find_semantic_links(self, sections: Dict[str, DocumentNode]) -> List[tuple]:
        """Поиск семантических связей между разделами с использованием Sentence Transformers"""
        
        # Проверяем и загружаем модель при необходимости
        if not self._ensure_semantic_model_loaded():
            return []
        
        semantic_links = []
        section_items = list(sections.items())
        
        print(f"Поиск семантических связей для {len(section_items)} разделов...")
        
        # Получаем тексты для анализа (заголовок + краткое содержание)
        texts = []
        section_ids = []
        
        for section_id, node in section_items:
            # Комбинируем заголовок с началом текста для лучшего контекста
            content_preview = node.text[:200] if node.text else ""
            combined_text = f"{node.title}. {content_preview}".strip()
            texts.append(combined_text)
            section_ids.append(section_id)
        
        try:
            # Получаем эмбеддинги для всех текстов
            embeddings = self.semantic_model.encode(texts)
            
            # Вычисляем матрицу косинусного сходства
            similarity_matrix = cosine_similarity(embeddings)
            
            # Ищем пары с высоким сходством
            for i in range(len(section_items)):
                for j in range(i + 1, len(section_items)):
                    similarity = similarity_matrix[i][j]
                    
                    if similarity >= self.semantic_threshold:
                        section_id_1 = section_ids[i]
                        section_id_2 = section_ids[j]
                        
                        # Не создаем связи между родителем и ребенком (уже есть иерархические)
                        node_1 = sections[section_id_1]
                        node_2 = sections[section_id_2]
                        
                        # Проверяем, что это не иерархическая связь
                        if not (node_1.parent == section_id_2 or node_2.parent == section_id_1):
                            # Не связываем разделы одного уровня, если они соседи
                            if not (node_1.level == node_2.level and abs(i - j) == 1):
                                semantic_links.append((section_id_1, section_id_2, similarity))
            
            print(f"Найдено {len(semantic_links)} семантических связей")
            
            # Сортируем по косинусному сходству по убыванию
            semantic_links.sort(key=lambda x: x[2], reverse=True)
            
            return semantic_links
            
        except Exception as e:
            print(f"Ошибка при поиске семантических связей: {e}")
            return []
    
    def build_graph_from_file(self, file_path: str) -> tuple[nx.DiGraph, dict]:
        """
        Основной метод для построения графа из файла любого типа
        
        Returns:
            tuple: (граф, информация о процессе парсинга)
        """
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Файл не найден: {file_path}")
        
        filename = os.path.basename(file_path)
        if not self.allowed_file(filename):
            raise ValueError(f"Неподдерживаемый формат файла. Поддерживаются: {', '.join(self.allowed_extensions)}")
        
        file_ext = filename.lower().split('.')[-1]
        processing_info = {
            'filename': filename,
            'file_extension': file_ext,
            'processing_method': '',
            'dedoc_available': False,
            'success': False,
            'error': None
        }
        
        # Очищаем предыдущие данные
        self.graph.clear()
        self.nodes.clear()
        
        try:
            # Проверяем доступность Dedoc
            dedoc_available = self.check_dedoc_availability()
            processing_info['dedoc_available'] = dedoc_available
            
            extracted_text = None
            
            # Пытаемся парсить через Dedoc если доступен
            if dedoc_available:
                try:
                    extracted_text = self.parse_with_dedoc(file_path)
                    if extracted_text and len(extracted_text.strip()) > 100:  # Проверяем качество извлечения
                        processing_info['processing_method'] = "Dedoc API"
                        processing_info['success'] = True
                    else:
                        raise Exception("Dedoc вернул недостаточно данных")
                except Exception as dedoc_error:
                    processing_info['error'] = f"Dedoc ошибка: {str(dedoc_error)[:100]}"
                    extracted_text = None
            
            # Если Dedoc не сработал, используем локальные методы
            if not extracted_text:
                try:
                    if file_ext == 'docx':
                        # Для DOCX используем специальный метод
                        extracted_text = self.parse_docx(file_path)
                        processing_info['processing_method'] = "Локальный DOCX парсер"
                    else:
                        extracted_text = self.parse_with_local_methods(file_path)
                        processing_info['processing_method'] = f"Локальный {file_ext.upper()} парсер"
                    
                    processing_info['success'] = True
                except Exception as local_error:
                    processing_info['error'] = f"Локальная ошибка: {str(local_error)}"
                    raise
            
            if not extracted_text:
                raise Exception("Не удалось извлечь текст из файла")
            
            # Строим граф из текста
            sections = self.extract_document_structure(extracted_text)
            self.build_hierarchy(sections)
            
            # Добавляем перекрестные ссылки (regex)
            regex_refs = 0
            for section_id, section in sections.items():
                full_content = section.title + " " + section.text
                references = self.find_cross_references(full_content)
                for ref_id in references:
                    if ref_id in sections and ref_id != section_id:
                        self.graph.add_edge(section_id, ref_id, relation_type='reference')
                        regex_refs += 1
            
            # Добавляем семантические связи
            semantic_refs = 0
            if self.enable_semantic_links:
                semantic_links = self.find_semantic_links(sections)
                for source_id, target_id, similarity in semantic_links:
                    # Избегаем дублирования с regex ссылками
                    if not self.graph.has_edge(source_id, target_id):
                        self.graph.add_edge(source_id, target_id, 
                                          relation_type='semantic', 
                                          similarity=similarity)
                        semantic_refs += 1
            
            processing_info['sections_found'] = len(sections)
            processing_info['edges_found'] = len(self.graph.edges())
            processing_info['regex_references'] = regex_refs
            processing_info['semantic_references'] = semantic_refs
            
            return self.graph, processing_info
            
        except Exception as e:
            processing_info['success'] = False
            processing_info['error'] = str(e)
            raise Exception(f"Ошибка при обработке файла {filename}: {str(e)}")
    
    def build_graph_from_text(self, text: str) -> nx.DiGraph:
        """Метод для построения графа из текста (для PDF, TXT и других форматов)"""
        # Очищаем предыдущие данные
        self.graph.clear()
        self.nodes.clear()
        
        # Строим структуру
        sections = self.extract_document_structure(text)
        
        # Создаем иерархию
        self.build_hierarchy(sections)
        
        # Добавляем перекрестные ссылки
        for section_id, section in sections.items():
            # Ищем ссылки в заголовке и тексте раздела
            full_content = section.title + " " + section.text
            references = self.find_cross_references(full_content)
            for ref_id in references:
                # Исключаем ссылки раздела на самого себя и проверяем существование целевого раздела
                if ref_id in sections and ref_id != section_id:
                    self.graph.add_edge(section_id, ref_id, relation_type='reference')
        
        return self.graph
    
    def get_section_as_json(self, section_id: str) -> dict:
        """Получение раздела в JSON формате для LLM"""
        if section_id not in self.nodes:
            return None
            
        node = self.nodes[section_id]
        
        # Получаем детей (иерархические связи)
        children = [n for n in self.graph.successors(section_id) 
                   if self.graph[section_id][n].get('relation_type') == 'hierarchy']
        
        # Получаем родителей (обычно один)
        parents = [n for n in self.graph.predecessors(section_id) 
                  if self.graph[n][section_id].get('relation_type') == 'hierarchy']
        
        # Получаем исходящие ссылки
        references_out = [target for target in self.graph.successors(section_id) 
                         if self.graph[section_id][target].get('relation_type') == 'reference']
        
        # Получаем входящие ссылки
        references_in = [source for source in self.graph.predecessors(section_id) 
                        if self.graph[source][section_id].get('relation_type') == 'reference']
        
        return {
            "id": node.id,
            "title": node.title,
            "text": node.text or "",
            "weight": len(node.title) + len(node.text or ""),
            "level": node.level,
            "children": sorted(children),
            "parents": parents,
            "references_out": references_out,
            "references_in": references_in,
        }
    
    def get_document_by_level_as_json(self, level_filter: str = "all", include_text: bool = True, max_sections: int = None) -> dict:
        """Получение документа с фильтрацией по уровням в JSON формате"""
        # Фильтруем разделы по уровню
        if level_filter == "all":
            filtered_nodes = self.nodes
        elif level_filter == "chapters":
            filtered_nodes = {k: v for k, v in self.nodes.items() if v.level == 1}
        elif level_filter == "subchapters":
            filtered_nodes = {k: v for k, v in self.nodes.items() if v.level <= 2}
        elif level_filter.startswith("level_"):
            try:
                target_level = int(level_filter.split("_")[1])
                filtered_nodes = {k: v for k, v in self.nodes.items() if v.level == target_level}
            except (IndexError, ValueError):
                return {"error": f"Неверный формат level_filter: {level_filter}"}
        else:
            return {"error": f"Неизвестный level_filter: {level_filter}"}
        
        # Сортируем отфильтрованные разделы
        sorted_sections = sorted(filtered_nodes.items(), key=lambda x: self._section_sort_key(x[0]))
        
        # Применяем ограничение только если max_sections указан
        if max_sections is not None:
            sorted_sections = sorted_sections[:max_sections]
        
        # Создаем JSON для каждого раздела
        sections = []
        for section_id, node in sorted_sections:
            section_data = self.get_section_as_json(section_id)
            if section_data:
                if not include_text:
                    section_data.pop('text', None)
                sections.append(section_data)
        
        # Статистика
        all_edges = list(self.graph.edges(data=True))
        hierarchy_edges = [e for e in all_edges if e[2].get('relation_type') == 'hierarchy']
        reference_edges = [e for e in all_edges if e[2].get('relation_type') == 'reference']
        
        level_stats = {}
        for node in self.nodes.values():
            level_stats[node.level] = level_stats.get(node.level, 0) + 1
        
        filtered_level_stats = {}
        for node in filtered_nodes.values():
            filtered_level_stats[node.level] = filtered_level_stats.get(node.level, 0) + 1
        
        return {
            "filter": {
                "level_filter": level_filter,
                "include_text": include_text,
                "max_sections": max_sections
            },
            "metadata": {
                "total_sections_in_document": len(self.nodes),
                "filtered_sections": len(filtered_nodes),
                "sections_shown": len(sections),
                "levels_in_document": sorted(set(node.level for node in self.nodes.values())),
                "levels_in_filter": sorted(set(node.level for node in filtered_nodes.values())),
                "level_distribution_document": level_stats,
                "level_distribution_filtered": filtered_level_stats,
                "hierarchy_connections": len(hierarchy_edges),
                "cross_references": len(reference_edges)
            },
            "sections": sections
        }
    
    
    def _section_sort_key(self, section_id: str) -> tuple:
        """Создание ключа для сортировки разделов в правильном порядке"""
        try:
            parts = [int(x) for x in section_id.split('.')]
            while len(parts) < 10:
                parts.append(0)
            return tuple(parts)
        except ValueError:
            return (float('inf'), section_id)
    
    
    def export_compact_structure(self, output_file: str = 'document_structure.json', include_content: bool = False):
        """Экспорт компактной структуры документа для LLM анализа"""
        
        # Сначала создаем все узлы как плоский список
        all_nodes = {}
        
        for section_id, node in self.nodes.items():
            # Получаем дочерние узлы (только ID)
            children_ids = []
            for target in self.graph.successors(section_id):
                edge_data = self.graph[section_id][target]
                if edge_data.get('relation_type') == 'hierarchy':
                    children_ids.append(target)
            
            # Сортируем детей по ID для консистентности
            children_ids.sort(key=self._section_sort_key)
            
            # Получаем ссылки на другие разделы (только ID)
            references_out = []
            semantic_out = []
            for target in self.graph.successors(section_id):
                edge_data = self.graph[section_id][target]
                relation_type = edge_data.get('relation_type')
                if relation_type == 'reference':
                    references_out.append(target)
                elif relation_type == 'semantic':
                    semantic_out.append(target)
            
            # Получаем входящие ссылки (только ID)
            references_in = []
            semantic_in = []
            for source in self.graph.predecessors(section_id):
                edge_data = self.graph[source][section_id]
                relation_type = edge_data.get('relation_type')
                if relation_type == 'reference':
                    references_in.append(source)
                elif relation_type == 'semantic':
                    semantic_in.append(source)
            
            # Формируем структуру узла
            node_structure = {
                "id": section_id,
                "title": node.title,
                "level": node.level,
            }
            
            # Добавляем контент только если запрошено
            if include_content:
                node_structure["content"] = node.text or ""
                node_structure["word_count"] = len(node.text.split()) if node.text else 0
                node_structure["char_count"] = len(node.text) if node.text else 0
            else:
                # Добавляем только базовую статистику
                node_structure["has_content"] = bool(node.text and node.text.strip())
                if node.text:
                    node_structure["content_length"] = len(node.text)
            
            # Добавляем связи только если они есть
            if children_ids:
                node_structure["children"] = children_ids
                
            if references_out:
                node_structure["references_to"] = references_out
                
            if references_in:
                node_structure["referenced_by"] = references_in
                
            if semantic_out:
                node_structure["semantic_links_to"] = semantic_out
                
            if semantic_in:
                node_structure["semantic_links_from"] = semantic_in
            
            all_nodes[section_id] = node_structure
        
        # Сортируем все узлы по их ID
        sorted_nodes = [all_nodes[section_id] for section_id in sorted(all_nodes.keys(), key=self._section_sort_key)]
        
        # Подсчитываем статистику по типам связей
        total_references = len([e for e in self.graph.edges(data=True) 
                               if e[2].get('relation_type') == 'reference'])
        total_semantic = len([e for e in self.graph.edges(data=True) 
                             if e[2].get('relation_type') == 'semantic'])
        
        level_distribution = {}
        for node in self.nodes.values():
            level_distribution[node.level] = level_distribution.get(node.level, 0) + 1
        
        # Формируем финальную структуру
        document_structure = {
            "document_info": {
                "total_sections": len(self.nodes),
                "total_cross_references": total_references,
                "total_semantic_links": total_semantic,
                "max_depth": max(node.level for node in self.nodes.values()) if self.nodes else 0,
                "level_distribution": level_distribution,
                "semantic_analysis_enabled": self.enable_semantic_links,
                "export_timestamp": __import__('datetime').datetime.now().isoformat()
            },
            "sections": sorted_nodes
        }
        
        # Сохраняем в файл
        import json
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(document_structure, f, ensure_ascii=False, indent=2)
        
        # Подсчитываем размер файла
        file_size = len(json.dumps(document_structure, ensure_ascii=False, indent=2))
        
        print(f"Структура документа экспортирована в {output_file}")
        print(f"Статистика:")
        print(f"   Разделов: {len(self.nodes)}")
        print(f"   Перекрестных ссылок: {total_references}")
        print(f"   Семантических связей: {total_semantic}")
        print(f"   Максимальная глубина: {max(node.level for node in self.nodes.values()) if self.nodes else 0}")
        print(f"   Включен контент: {'Да' if include_content else 'Нет'}")
        print(f"   Семантический анализ: {'Да' if self.enable_semantic_links else 'Нет'}")
        print(f"   Размер файла: {file_size:,} символов ({file_size/1024:.1f} KB)")
        
        return document_structure
