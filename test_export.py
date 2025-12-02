from lexical_graph import LexicalGraphBuilder
import json
import os
import sys

def test_compact_export(file_path=None):
    """Тестируем компактный экспорт"""
    print("Тестируем компактный экспорт...")
    
    # Если путь не передан, используем аргумент командной строки или файл по умолчанию
    if file_path is None:
        if len(sys.argv) > 1:
            file_path = sys.argv[1]
        else:
            file_path = "договор_обучение.pdf"
    
    print(f"Обрабатываем файл: {file_path}")
    
    if not os.path.exists(file_path):
        print(f"Файл {file_path} не найден")
        return
    
    try:
        builder = LexicalGraphBuilder()
        
        # Загружаем документ (может зависнуть на Dedoc)
        print("Загружаем документ...")
        graph, info = builder.build_graph_from_file(file_path)
        
        print(f"Документ загружен: {info.get('sections_found', 0)} разделов")
        
        # Создаем имя выходного файла на основе исходного
        base_name = os.path.splitext(os.path.basename(file_path))[0]
        output_file = f"{base_name}_structure.json"
        print(f"Сохраняем в: {output_file}")
        
        builder.export_compact_structure(output_file, include_content=False)
        
        # Проверяем размер файла
        file_size = os.path.getsize(output_file)
        print(f"Размер файла: {file_size:,} байт ({file_size/1024:.1f} КБ)")
        
        # Проверяем структуру
        with open(output_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        print(f"Статистика:")
        print(f"   Разделов: {data['document_info']['total_sections']}")
        print(f"   Перекрестных ссылок: {data['document_info']['total_cross_references']}")
        
        # Проверяем формат связей
        sections_with_refs = 0
        for section in data['sections']:
            if 'references_to' in section or 'referenced_by' in section:
                sections_with_refs += 1
                
                # Проверяем первый раздел со связями
                if sections_with_refs == 1:
                    print(f"\nПример связей (раздел {section['id']}):")
                    if 'references_to' in section:
                        print(f"   Ссылается на: {section['references_to']}")
                    if 'referenced_by' in section:
                        print(f"   На него ссылаются: {section['referenced_by']}")
                    break
        
        print(f"   Разделов со связями: {sections_with_refs}")
        
    except Exception as e:
        print(f"Ошибка: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    if len(sys.argv) == 2:
        test_compact_export(sys.argv[1])
    elif len(sys.argv) == 1:
        test_compact_export()
    else:
        print("Использование:")
        print(f"  python {sys.argv[0]} [путь_к_файлу]")
        print("Примеры:")
        print(f"  python {sys.argv[0]} договор_обучение.pdf")
        print(f"  python {sys.argv[0]} /path/to/document.docx")
        print(f"  python {sys.argv[0]}  # использует договор_обучение.pdf")
