"""
Тестирование NVIDIA эмбеддингов для семантического анализа документов
"""

import sys
import os
import argparse
sys.path.append(os.path.dirname(__file__))

# Загружаем переменные окружения из .env файла
try:
    from dotenv import load_dotenv
    load_dotenv()
    print("Переменные окружения загружены из .env файла")
except ImportError:
    print("python-dotenv не установлен. Переменные окружения нужно устанавливать вручную.")

from lexical_graph import LexicalGraphBuilder, NvidiaEmbedder
import numpy as np
import json
from datetime import datetime

try:
    from sklearn.metrics.pairwise import cosine_similarity
    SKLEARN_AVAILABLE = True
except ImportError:
    print("scikit-learn не установлен. Используется numpy для вычисления сходства.")
    SKLEARN_AVAILABLE = False
    
    def cosine_similarity(X, Y=None):
        """Простая реализация косинусного сходства с numpy"""
        if Y is None:
            Y = X
        
        # Нормализация векторов
        X_norm = X / np.linalg.norm(X, axis=1, keepdims=True)
        Y_norm = Y / np.linalg.norm(Y, axis=1, keepdims=True)
        
        # Вычисляем скалярное произведение
        return np.dot(X_norm, Y_norm.T)

def test_nvidia_models(sections):
    """Тестирование различных NVIDIA моделей с реальными разделами документа"""
    
    # Доступные модели для тестирования
    models_to_test = [
        "baai/bge-m3",
        "nvidia/nv-embedqa-mistral-7b-v2",
        "nvidia/llama-3_2-nemoretriever-1b-vlm-embed-v1"
    ]
    
    # Берем тексты из реальных разделов
    test_texts = []
    section_ids = []
    
    for section_id, node in list(sections.items())[:8]:  # Берем первые 8 разделов
        content_preview = node.text[:300] if node.text else ""
        combined_text = f"{node.title}. {content_preview}".strip()
        test_texts.append(combined_text)
        section_ids.append(section_id)
    
    if not test_texts:
        print("Нет разделов для тестирования моделей")
        return
    
    print("=== Тестирование NVIDIA моделей ===\n")
    
    for model_name in models_to_test:
        print(f"Тестирование модели: {model_name}")
        
        try:
            # Создаем эмбеддер для конкретной модели
            embedder = NvidiaEmbedder(model_name=model_name)
            
            # Получаем эмбеддинги
            embeddings = embedder.get_embeddings(test_texts)
            
            if embeddings is not None and len(embeddings) > 0:
                print(f"Успешно получено {len(embeddings)} эмбеддингов")
                print(f"   Размерность: {len(embeddings[0])}")
                
                # Вычисляем матрицу сходства
                similarity_matrix = cosine_similarity(embeddings)
                
                # Находим самые похожие пары
                similarities = []
                for i in range(len(test_texts)):
                    for j in range(i+1, len(test_texts)):
                        sim = similarity_matrix[i][j]
                        similarities.append((i, j, sim))
                
                # Сортируем по сходству
                similarities.sort(key=lambda x: x[2], reverse=True)
                
                print("   Топ-3 семантически схожие пары:")
                for i, j, sim in similarities[:3]:
                    title1 = sections[section_ids[i]].title[:40] + "..." if len(sections[section_ids[i]].title) > 40 else sections[section_ids[i]].title
                    title2 = sections[section_ids[j]].title[:40] + "..." if len(sections[section_ids[j]].title) > 40 else sections[section_ids[j]].title
                    print(f"   {sim:.3f}: '{title1}' <-> '{title2}'")
                
                # Статистика распределения
                sim_values = [x[2] for x in similarities]
                percentiles = [50, 70, 80, 90, 95]
                print("   Перцентили сходства:")
                for p in percentiles:
                    val = np.percentile(sim_values, p)
                    print(f"     {p}%: {val:.3f}")
                    
            else:
                print(f"Не удалось получить эмбеддинги")
                
        except Exception as e:
            print(f"Ошибка: {e}")
        
        print("-" * 60)

def test_with_document(file_path: str):
    """Тестирование семантического анализа с реальным документом"""
    
    print(f"\n=== Анализ документа: {os.path.basename(file_path)} ===\n")
    
    if not os.path.exists(file_path):
        print(f"Ошибка: Файл {file_path} не найден")
        return
    
    # Создаем экземпляр LexicalGraphBuilder
    builder = LexicalGraphBuilder()
    
    try:
        # Обрабатываем документ
        print("Обработка документа...")
        graph, processing_info = builder.build_graph_from_file(file_path)
        
        # Получаем разделы из построенного графа
        sections = builder.nodes
        
        if not sections:
            print("Не удалось извлечь разделы из документа")
            return
        
        print(f"Извлечено {len(sections)} разделов")
        
        # Показываем структуру документа
        print("\nСтруктура документа:")
        for section_id, node in list(sections.items())[:10]:  # Показываем первые 10
            level_indent = "  " * (node.level - 1)
            title_preview = node.title[:60] + "..." if len(node.title) > 60 else node.title
            print(f"{level_indent}{section_id}: {title_preview}")
        
        if len(sections) > 10:
            print(f"  ... и еще {len(sections) - 10} разделов")
        
        # Читаем настройки из переменных окружения
        default_model = os.getenv('NVIDIA_DEFAULT_MODEL', 'baai/bge-m3')
        threshold = float(os.getenv('SEMANTIC_THRESHOLD', 0.8))
        percentile = int(os.getenv('SEMANTIC_PERCENTILE', 95))
        max_links = int(os.getenv('MAX_SEMANTIC_LINKS', 30))
        
        print(f"\n--- Анализ семантических связей ---")
        print(f"Модель: {default_model}")
        print(f"Порог: {threshold}, Перцентиль: {percentile}, Макс.связей: {max_links}")
        
        config_start_time = datetime.now()
        
        # Настраиваем параметры
        builder.set_semantic_settings(
            use_nvidia=True,
            model_name=default_model,
            threshold=threshold,
            percentile=percentile,
            max_links=max_links
        )
        
        # Ищем семантические связи
        semantic_links = builder.find_semantic_links(sections)
        
        config_duration = (datetime.now() - config_start_time).total_seconds()
        
        print(f"Найдено семантических связей: {len(semantic_links)} (время: {config_duration:.1f}с)")
        
        # Сохраняем компактные результаты в JSON
        save_compact_results(os.path.basename(file_path), semantic_links, sections, builder)
        
        print(f"Анализ завершен")
        print(f"Общее количество найденных связей: {len(semantic_links)}")
            
    except Exception as e:
        print(f"Ошибка при обработке документа: {e}")
        import traceback
        traceback.print_exc()

def save_compact_results(document_name, semantic_links, sections, builder):
    """Ультра-компактное сохранение - только заголовки 1 уровня и связи в одну строку"""
    
    # Только разделы 1-го уровня
    level1 = {}
    for sid, node in sections.items():
        if node.level == 1:
            # Собираем все связи для этого раздела
            children = []
            refs_out = []
            refs_in = []
            sem_out = []
            sem_in = []
            
            # Иерархические связи (дети)
            for target in builder.graph.successors(sid):
                edge = builder.graph[sid][target]
                rel_type = edge.get('relation_type', edge.get('type', 'hierarchy'))
                if rel_type == 'hierarchy':
                    children.append(target)
                elif rel_type == 'reference':
                    refs_out.append(target)
            
            # Перекрестные ссылки (входящие)
            for source in builder.graph.predecessors(sid):
                edge = builder.graph[source][sid]
                rel_type = edge.get('relation_type', edge.get('type', 'hierarchy'))
                if rel_type == 'reference':
                    refs_in.append(source)
            
            # Семантические связи
            for source, target, similarity in semantic_links:
                if source == sid:
                    sem_out.append(target)
                elif target == sid:
                    sem_in.append(source)
            
            # Компактная запись
            data = {"id": sid, "title": node.title}
            if children: data["ch"] = ",".join(children)
            if refs_out: data["ro"] = ",".join(refs_out)
            if refs_in: data["ri"] = ",".join(refs_in)
            if sem_out: data["so"] = ",".join(sem_out)
            if sem_in: data["si"] = ",".join(sem_in)
            
            level1[sid] = data
    
    # Ультра-компактный результат
    result = {
        "doc": document_name,
        "sections": level1
    }
    
    # Сохраняем с названием документа
    doc_name = os.path.splitext(document_name)[0]  # Убираем расширение
    filename = f"{doc_name}.json"
    
    with open(filename, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    
    file_size = os.path.getsize(filename)
    print(f"Сохранено: {filename} ({file_size} байт)")
    return filename

def compare_percentile_filtering():
    """Сравнение различных подходов к фильтрации по перцентилям"""
    
    print("\n=== Сравнение методов фильтрации ===\n")
    
    # Генерируем случайные значения сходства для демонстрации
    np.random.seed(42)
    similarities = np.random.beta(2, 5, 1000)  # Распределение с перекосом к низким значениям
    
    percentiles = [70, 80, 85, 90, 95]
    thresholds = [0.6, 0.7, 0.75, 0.8, 0.85]
    
    print("Анализ распределения значений сходства:")
    print(f"Общее количество пар: {len(similarities)}")
    print(f"Среднее сходство: {np.mean(similarities):.3f}")
    print(f"Стандартное отклонение: {np.std(similarities):.3f}")
    print()
    
    print("Фильтрация по перцентилям:")
    for p in percentiles:
        threshold = np.percentile(similarities, p)
        filtered = similarities[similarities >= threshold]
        print(f"  {p:2d}% перцентиль (порог {threshold:.3f}): {len(filtered):4d} связей ({len(filtered)/len(similarities)*100:.1f}%)")
    
    print("\nФильтрация по фиксированным порогам:")
    for t in thresholds:
        filtered = similarities[similarities >= t]
        percentile = (similarities <= t).mean() * 100
        print(f"  Порог {t:.2f} ({percentile:.1f}% перцентиль): {len(filtered):4d} связей ({len(filtered)/len(similarities)*100:.1f}%)")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Тестирование NVIDIA эмбеддингов")
    parser.add_argument("--document", "-d", type=str, help="Путь к документу для анализа")
    parser.add_argument("--models", "-m", action="store_true", help="Тестировать различные модели")
    parser.add_argument("--percentiles", "-p", action="store_true", help="Анализ перцентилей")
    
    args = parser.parse_args()
    
    print("Запуск тестирования NVIDIA эмбеддингов\n")
    
    if args.document:
        # Анализ конкретного документа
        test_with_document(args.document)
    else:
        print("Использование: python test_nvidia_embeddings.py --document путь/к/документу")
        print("Дополнительные опции:")
        print("  --models  - тестирование различных NVIDIA моделей")
        print("  --percentiles - анализ методов фильтрации по перцентилям")
        
    if args.percentiles:
        # Сравниваем методы фильтрации
        compare_percentile_filtering()
    
    print("\nТестирование завершено!")
