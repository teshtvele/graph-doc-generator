#!/usr/bin/env python3
"""
Тест семантического анализа документов с Sentence Transformers
"""

import sys
import os
from lexical_graph import LexicalGraphBuilder

def test_semantic_analysis(file_path):
    """Тестируем семантический анализ документа"""
    
    if not os.path.exists(file_path):
        print(f"Файл не найден: {file_path}")
        return
    
    print(f"Тестируем семантический анализ для: {file_path}")
    print("=" * 60)
    
    try:
        # Создаем анализатор
        builder = LexicalGraphBuilder()
        
        # Проверяем доступность семантической модели
        if not builder.enable_semantic_links:
            print("Семантический анализ отключен или недоступен")
            print("Установите: pip install sentence-transformers scikit-learn")
            return
        
        print("Семантическая модель загружена")
        print(f"Порог схожести: {builder.semantic_threshold}")
        print()
        
        # Обрабатываем документ
        graph, info = builder.build_graph_from_file(file_path)
        
        # Выводим статистику
        print("Результаты анализа:")
        print(f"   Всего разделов: {info['sections_found']}")
        print(f"   Regex ссылок: {info.get('regex_references', 0)}")
        print(f"   Семантических связей: {info.get('semantic_references', 0)}")
        print(f"   Всего связей: {info['edges_found']}")
        print()
        
        # Показываем примеры семантических связей
        semantic_edges = [(s, t, d) for s, t, d in builder.graph.edges(data=True) 
                         if d.get('relation_type') == 'semantic']
        
        if semantic_edges:
            print(f"Примеры семантических связей (топ-5):")
            # Сортируем по силе связи
            semantic_edges.sort(key=lambda x: x[2].get('similarity', 0), reverse=True)
            
            for i, (source, target, data) in enumerate(semantic_edges[:5]):
                similarity = data.get('similarity', 0)
                source_node = builder.nodes[source]
                target_node = builder.nodes[target]
                
                print(f"\n{i+1}. Сходство: {similarity:.3f}")
                print(f"   {source}: {source_node.title}")
                print(f"   {target}: {target_node.title}")
        else:
            print("Семантические связи не найдены")
        
        # Сохраняем результат
        output_name = os.path.splitext(os.path.basename(file_path))[0]
        builder.export_compact_structure(f"{output_name}_semantic_analysis.json", include_content=False)
        
    except Exception as e:
        print(f"Ошибка: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Использование: python test_semantic.py <путь_к_файлу>")
        print("Пример: python test_semantic.py договор_обучение.pdf")
        sys.exit(1)
    
    file_path = sys.argv[1]
    test_semantic_analysis(file_path)
