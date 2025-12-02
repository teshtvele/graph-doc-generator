/**
 * Веб-приложение для визуализации структуры юридических документов
 * Использует D3.js для интерактивной визуализации графов
 */

class DocumentVisualization {
    constructor() {
        this.svg = null;
        this.simulation = null;
        this.graphData = null;
        this.selectedNode = null;
        
        this.width = 800;
        this.height = 600;
        
        this.initializeUI();
        this.setupEventListeners();
        this.initSemanticSettings();
    }
    
    initializeUI() {
        // Создаем SVG контейнер
        const container = d3.select('#graph-container');
        this.svg = container.append('svg')
            .attr('width', '100%')
            .attr('height', '100%')
            .attr('viewBox', `0 0 ${this.width} ${this.height}`);
        
        // Создаем zoom поведение
        this.zoom = d3.zoom()
            .scaleExtent([0.1, 4])
            .on('zoom', (event) => {
                this.svg.select('.graph-group')
                    .attr('transform', event.transform);
            });
        
        // Применяем zoom к SVG
        this.svg.call(this.zoom);
        
        // Группа для графа
        this.svg.append('g').attr('class', 'graph-group');
    }
    
    setupEventListeners() {
        // Безопасно добавляем обработчики только если элементы существуют
        
        const uploadBtn = document.getElementById('upload-btn');
        if (uploadBtn) {
            uploadBtn.addEventListener('click', () => {
                this.uploadAndProcessDocument();
            });
        } else {
            console.warn('Элемент upload-btn не найден');
        }
        
        const levelFilter = document.getElementById('level-filter');
        if (levelFilter) {
            levelFilter.addEventListener('input', (e) => {
                const maxLevel = parseInt(e.target.value);
                if (maxLevel >= 1) {
                    this.updateVisualization(`levels1-${maxLevel}`);
                }
            });
        } else {
            console.warn('Элемент level-filter не найден');
        }
        
        const resetZoomBtn = document.getElementById('reset-zoom');
        if (resetZoomBtn) {
            resetZoomBtn.addEventListener('click', () => {
                this.resetZoom();
            });
        } else {
            console.warn('Элемент reset-zoom не найден');
        }
        
        const clearSelectionBtn = document.getElementById('clear-selection');
        if (clearSelectionBtn) {
            clearSelectionBtn.addEventListener('click', () => {
                this.clearSelection();
            });
        } else {
            console.warn('Элемент clear-selection не найден');
        }
        
        const exportDataBtn = document.getElementById('export-data');
        if (exportDataBtn) {
            exportDataBtn.addEventListener('click', () => {
                this.exportData();
            });
        } else {
            console.warn('Элемент export-data не найден');
        }
    }
    
    async uploadAndProcessDocument() {
        const fileInput = document.getElementById('file-input');
        if (!fileInput) {
            console.error('Элемент file-input не найден');
            this.showMessage('Ошибка: элемент выбора файла не найден', 'error');
            return;
        }
        
        const file = fileInput.files[0];
        
        if (!file) {
            this.showMessage('Пожалуйста, выберите файл для загрузки.', 'error');
            return;
        }
        
        // Проверяем формат файла
        const allowedTypes = [
            'application/pdf',
            'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            'application/msword',
            'text/plain'
        ];
        
        if (!allowedTypes.includes(file.type)) {
            this.showMessage('Поддерживаются только файлы: PDF, DOCX, DOC, TXT', 'error');
            return;
        }
        
        this.showLoading(true);
        
        try {
            // Создаем FormData для отправки файла
            const formData = new FormData();
            formData.append('file', file);
            
            // Отправляем файл на сервер
            const response = await fetch('/api/upload_document', {
                method: 'POST',
                body: formData
            });
            
            const result = await response.json();
            
            if (result.success) {
                this.updateStats(result.stats);
                
                // Обновляем настройки фильтра уровней на основе данных документа
                if (result.stats.levels) {
                    this.updateLevelFilterSettings(result.stats.levels);
                }
                
                this.enableControls();
                await this.updateVisualization('levels1-2'); // Показываем уровни 1-2 по умолчанию
                
                // Формируем сообщение с информацией о методе обработки
                let message = `Документ "${file.name}" успешно обработан!`;
                if (result.processing_method) {
                    message += `\nМетод обработки: ${result.processing_method}`;
                }
                if (result.dedoc_available !== undefined) {
                    message += `\nDedoc API: ${result.dedoc_available ? 'доступен' : 'недоступен'}`;
                }
                
                // Показываем информацию о сохраненных файлах
                if (result.saved_files && result.saved_files.length > 0) {
                    this.showSavedFiles(result.saved_files);
                    message += `\nСохранено ${result.saved_files.length} JSON файлов.`;
                }
                
                this.showMessage(message, 'success');
            } else {
                this.showMessage(result.error, 'error');
            }
        } catch (error) {
            this.showMessage('Ошибка при обработке файла: ' + error.message, 'error');
        } finally {
            this.showLoading(false);
        }
    }

    async loadDocument() {
        this.showLoading(true);
        
        try {
            const response = await fetch('/api/load_document', {
                method: 'POST'
            });
            
            const result = await response.json();
            
            if (result.success) {
                this.updateStats(result.stats);
                this.enableControls();
                await this.updateVisualization('levels1-2'); // Показываем уровни 1-2 по умолчанию
                
                // Показываем информацию о сохраненных файлах
                if (result.saved_files && result.saved_files.length > 0) {
                    this.showSavedFiles(result.saved_files);
                    this.showMessage(`Документ загружен! Сохранено ${result.saved_files.length} JSON файлов.`, 'success');
                } else {
                    this.showMessage('Документ успешно загружен!', 'success');
                }
            } else {
                this.showMessage(result.error, 'error');
            }
        } catch (error) {
            this.showMessage('Ошибка загрузки: ' + error.message, 'error');
        } finally {
            this.showLoading(false);
        }
    }
    
    async updateVisualization(levelFilter = 'all') {
        this.showLoading(true);
        
        try {
            const response = await fetch(`/api/graph_data?level=${levelFilter}`);
            const data = await response.json();
            
            this.graphData = data;
            this.renderGraph(data);
            this.updateVisibleStats(data);
        } catch (error) {
            this.showMessage('Ошибка получения данных: ' + error.message, 'error');
        } finally {
            this.showLoading(false);
        }
    }
    
    renderGraph(data) {
        // Очищаем предыдущий граф
        this.svg.select('.graph-group').selectAll('*').remove();
        
        if (!data.nodes || data.nodes.length === 0) {
            this.showMessage('Нет данных для отображения', 'info');
            return;
        }
        
        const group = this.svg.select('.graph-group');
        
        // Создаем симуляцию с улучшенными силами для направленного графа
        this.simulation = d3.forceSimulation(data.nodes)
            .force('link', d3.forceLink(data.edges)
                .id(d => d.id)
                .distance(d => {
                    // Разные расстояния для разных типов связей
                    if (d.type === 'hierarchy') {
                        return Math.max(60, Math.min(120, d.source.level * 40));
                    } else {
                        return 150; // Перекрестные ссылки подальше
                    }
                })
                .strength(d => d.type === 'hierarchy' ? 0.8 : 0.3))
            .force('charge', d3.forceManyBody()
                .strength(d => {
                    // Более сильное отталкивание для узлов высокого уровня
                    return d.level === 1 ? -800 : d.level === 2 ? -400 : -200;
                }))
            .force('center', d3.forceCenter(this.width / 2, this.height / 2))
            .force('collision', d3.forceCollide()
                .radius(d => Math.max(20, Math.min(30, Math.sqrt(d.weight / 50) + 10))))
            .force('radial', d3.forceRadial(
                d => d.level * 100, // Радиальное расположение по уровням
                this.width / 2,
                this.height / 2
            ).strength(0.3));
        
        // Создаем связи
        const links = group.selectAll('.link')
            .data(data.edges)
            .enter()
            .append('line')
            .attr('class', d => `link ${d.type}`)
            .attr('stroke', d => {
                if (d.type === 'hierarchy') return '#666';
                if (d.type === 'semantic') return '#9b59b6';
                return '#e74c3c';
            })
            .attr('stroke-width', d => {
                if (d.type === 'hierarchy') return 2;
                if (d.type === 'semantic') return 1.2;
                return 1.5;
            })
            .attr('stroke-dasharray', d => d.type === 'semantic' ? '5,5' : null)
            .attr('marker-end', d => {
                if (d.type === 'hierarchy') return 'url(#arrow-hierarchy)';
                if (d.type === 'semantic') return 'url(#arrow-semantic)';
                return 'url(#arrow-reference)';
            });
        
        // Создаем маркеры для стрелок (определяем их в defs)
        const defs = this.svg.select('defs').empty() ? this.svg.append('defs') : this.svg.select('defs');
        
        // Стрелка для иерархических связей
        defs.selectAll('#arrow-hierarchy').remove();
        defs.append('marker')
            .attr('id', 'arrow-hierarchy')
            .attr('viewBox', '0 -3 6 6')
            .attr('refX', 18) // Ближе к узлу
            .attr('refY', 0)
            .attr('markerWidth', 4)
            .attr('markerHeight', 4)
            .attr('orient', 'auto')
            .append('path')
            .attr('d', 'M0,-3L6,0L0,3')
            .style('fill', '#666')
            .style('stroke', 'none');
        
        // Стрелка для перекрестных ссылок
        defs.selectAll('#arrow-reference').remove();
        defs.append('marker')
            .attr('id', 'arrow-reference')
            .attr('viewBox', '0 -3 6 6')
            .attr('refX', 18) // Ближе к узлу
            .attr('refY', 0)
            .attr('markerWidth', 4)
            .attr('markerHeight', 4)
            .attr('orient', 'auto')
            .append('path')
            .attr('d', 'M0,-3L6,0L0,3')
            .style('fill', '#e74c3c')
            .style('stroke', 'none');
        
        // Стрелка для семантических связей
        defs.selectAll('#arrow-semantic').remove();
        defs.append('marker')
            .attr('id', 'arrow-semantic')
            .attr('viewBox', '0 -3 6 6')
            .attr('refX', 18) // Ближе к узлу
            .attr('refY', 0)
            .attr('markerWidth', 4)
            .attr('markerHeight', 4)
            .attr('orient', 'auto')
            .append('path')
            .attr('d', 'M0,-3L6,0L0,3')
            .style('fill', '#9b59b6')
            .style('stroke', 'none');
        
        // Создаем узлы
        const nodes = group.selectAll('.node')
            .data(data.nodes)
            .enter()
            .append('g')
            .attr('class', 'node-group')
            .call(d3.drag()
                .on('start', this.dragStarted.bind(this))
                .on('drag', this.dragged.bind(this))
                .on('end', this.dragEnded.bind(this)));
        
        // Круги узлов
        nodes.append('circle')
            .attr('class', 'node')
            .attr('r', d => Math.max(8, Math.min(15, Math.sqrt(d.weight / 50))))
            .attr('fill', d => this.getNodeColor(d.level))
            .on('click', (event, d) => {
                event.stopPropagation();
                this.selectNode(d);
            })
            .on('mouseover', (event, d) => {
                this.showTooltip(event, d);
            })
            .on('mouseout', () => {
                this.hideTooltip();
            });
        
        // Подписи узлов
        nodes.append('text')
            .attr('class', 'node-text')
            .attr('dy', -20)
            .text(d => d.id)
            .style('font-size', '11px')
            .style('font-weight', 'bold');
        
        // Подписи заголовков (для крупных узлов)
        nodes.filter(d => d.level <= 2)
            .append('text')
            .attr('class', 'node-text')
            .attr('dy', 25)
            .text(d => this.truncateText(d.title, 20))
            .style('font-size', '9px')
            .style('fill', '#666');
        
        // Обновление позиций при симуляции
        this.simulation.on('tick', () => {
            links
                .attr('x1', d => d.source.x)
                .attr('y1', d => d.source.y)
                .attr('x2', d => d.target.x)
                .attr('y2', d => d.target.y);
            
            nodes
                .attr('transform', d => `translate(${d.x},${d.y})`);
        });
        
        // Клик по фону для сброса выделения
        this.svg.on('click', (event) => {
            if (event.target.tagName === 'svg') {
                this.clearSelection();
            }
        });
    }
    
    getNodeColor(level) {
        const colors = {
            1: '#ff9999',  // Красноватый для глав
            2: '#99ccff',  // Голубой для подглав
            3: '#99ff99',  // Зеленоватый для подразделов
            4: '#ffcc99'   // Оранжевый для подподразделов
        };
        return colors[level] || '#e6e6e6'; // Серый для остальных уровней
    }
    
    selectNode(node) {
        // Снимаем выделение с предыдущих узлов и связей
        this.svg.selectAll('.node').classed('selected', false);
        this.svg.selectAll('.link').style('opacity', null).style('stroke-width', null);
        
        // Выделяем новый узел
        this.svg.selectAll('.node')
            .filter(d => d.id === node.id)
            .classed('selected', true);
        
        // Подсвечиваем связанные узлы и связи
        if (this.graphData) {
            // Находим все связи с этим узлом
            const relatedEdges = this.graphData.edges.filter(e => 
                e.source === node.id || e.target === node.id);
            
            const relatedNodeIds = new Set();
            relatedNodeIds.add(node.id);
            
            relatedEdges.forEach(edge => {
                relatedNodeIds.add(edge.source);
                relatedNodeIds.add(edge.target);
            });
            
            // Затемняем не связанные узлы
            this.svg.selectAll('.node')
                .style('opacity', d => relatedNodeIds.has(d.id) ? 1 : 0.3);
            
            // Подсвечиваем связанные связи
            this.svg.selectAll('.link')
                .style('opacity', d => {
                    const isRelated = d.source.id === node.id || d.target.id === node.id;
                    return isRelated ? 1 : 0.1;
                })
                .style('stroke-width', d => {
                    const isRelated = d.source.id === node.id || d.target.id === node.id;
                    return isRelated ? (d.type === 'hierarchy' ? 4 : 3) : null;
                });
        }
        
        this.selectedNode = node;
        this.showSectionInfo(node.id);
    }
    
    async showSectionInfo(sectionId) {
        try {
            const response = await fetch(`/api/section/${sectionId}`);
            const section = await response.json();
            
            if (section.error) {
                document.getElementById('section-info').innerHTML = 
                    `<p class="error">Ошибка: ${section.error}</p>`;
                return;
            }
            
            const infoContainer = document.getElementById('section-info');
            
            infoContainer.innerHTML = `
                <h4>Раздел ${section.id}</h4>
                <p><strong>Заголовок:</strong> ${section.title}</p>
                <p><strong>Уровень:</strong> ${section.level}</p>
                <p><strong>Размер:</strong> ${section.weight} символов (заголовок + текст)</p>
                
                ${section.text && section.text.trim() ? `
                    <div style="margin: 10px 0;">
                        <strong>Содержание:</strong>
                        <div style="background: #f8f9fa; padding: 8px; border-radius: 4px; margin: 5px 0; max-height: 120px; overflow-y: auto; font-size: 12px; line-height: 1.4;">
                            ${section.text.length > 200 ? section.text.substring(0, 200) + '...' : section.text}
                        </div>
                    </div>
                ` : '<p style="color: #666; font-style: italic;">Текстовое содержимое отсутствует</p>'}
                
                ${section.children && section.children.length > 0 ? `
                    <div style="margin: 10px 0;">
                        <strong>Дочерние разделы (${section.children.length}):</strong>
                        <ul class="reference-list">
                            ${section.children.map(child => 
                                `<li class="reference-item" onclick="highlightNode('${child}')" title="Перейти к разделу ${child}">${child}</li>`
                            ).join('')}
                        </ul>
                    </div>
                ` : ''}
                
                ${section.references_out && section.references_out.length > 0 ? `
                    <div style="margin: 10px 0;">
                        <strong>Ссылается на (${section.references_out.length}):</strong>
                        <ul class="reference-list">
                            ${section.references_out.map(ref => 
                                `<li class="reference-item" onclick="highlightNode('${ref}')" title="Перейти к разделу ${ref}">${ref}</li>`
                            ).join('')}
                        </ul>
                    </div>
                ` : ''}
                
                ${section.references_in && section.references_in.length > 0 ? `
                    <div style="margin: 10px 0;">
                        <strong>Ссылки на этот раздел (${section.references_in.length}):</strong>
                        <ul class="reference-list">
                            ${section.references_in.map(ref => 
                                `<li class="reference-item" onclick="highlightNode('${ref}')" title="Перейти к разделу ${ref}">${ref}</li>`
                            ).join('')}
                        </ul>
                    </div>
                ` : ''}
            `;
            
        } catch (error) {
            document.getElementById('section-info').innerHTML = 
                `<p class="error">Ошибка загрузки информации о разделе: ${error.message}</p>`;
        }
    }
    
    showTooltip(event, node) {
        // Создаем тултип если его нет
        let tooltip = d3.select('.tooltip');
        if (tooltip.empty()) {
            tooltip = d3.select('body').append('div')
                .attr('class', 'tooltip')
                .style('position', 'absolute')
                .style('background', 'rgba(0,0,0,0.8)')
                .style('color', 'white')
                .style('padding', '10px')
                .style('border-radius', '5px')
                .style('pointer-events', 'none')
                .style('font-size', '12px')
                .style('z-index', '1000')
                .style('opacity', 0);
        }
        
        tooltip.transition().duration(200).style('opacity', 1);
        tooltip.html(`
            <strong>Раздел ${node.id}</strong><br>
            ${node.title}<br>
            <small>Уровень: ${node.level}, Размер: ${node.weight} символов</small>
        `)
        .style('left', (event.pageX + 10) + 'px')
        .style('top', (event.pageY - 10) + 'px');
    }
    
    hideTooltip() {
        d3.select('.tooltip').transition().duration(200).style('opacity', 0);
    }
    
    resetZoom() {
        if (this.svg && this.zoom) {
            this.svg.transition().duration(750).call(
                this.zoom.transform,
                d3.zoomIdentity
            );
        }
    }
    
    exportData() {
        if (this.graphData) {
            const dataStr = JSON.stringify(this.graphData, null, 2);
            const dataBlob = new Blob([dataStr], {type: 'application/json'});
            const url = URL.createObjectURL(dataBlob);
            const link = document.createElement('a');
            link.href = url;
            link.download = 'document_graph_data.json';
            link.click();
            URL.revokeObjectURL(url);
        }
    }
    
    clearSelection() {
        // Сбрасываем выделение
        this.svg.selectAll('.node').classed('selected', false);
        this.svg.selectAll('.node').style('opacity', 1);
        this.svg.selectAll('.link').style('opacity', null).style('stroke-width', null);
        
        this.selectedNode = null;
        document.getElementById('section-info').innerHTML = 
            '<p style="color: #666; text-align: center;">Выберите раздел на графе</p>';
    }
    
    // Добавляем функцию для показа пути между узлами
    highlightPath(fromNodeId, toNodeId) {
        if (!this.graphData) return;
        
        // Простой поиск пути (для сложных графов нужен алгоритм поиска пути)
        const path = this.findPath(fromNodeId, toNodeId);
        
        if (path.length > 0) {
            // Подсвечиваем путь
            this.svg.selectAll('.link')
                .style('opacity', d => {
                    for (let i = 0; i < path.length - 1; i++) {
                        if ((d.source.id === path[i] && d.target.id === path[i + 1]) ||
                            (d.target.id === path[i] && d.source.id === path[i + 1])) {
                            return 1;
                        }
                    }
                    return 0.1;
                })
                .style('stroke-width', d => {
                    for (let i = 0; i < path.length - 1; i++) {
                        if ((d.source.id === path[i] && d.target.id === path[i + 1]) ||
                            (d.target.id === path[i] && d.source.id === path[i + 1])) {
                            return 4;
                        }
                    }
                    return null;
                });
                
            // Подсвечиваем узлы пути
            this.svg.selectAll('.node')
                .style('opacity', d => path.includes(d.id) ? 1 : 0.3)
                .classed('selected', d => path.includes(d.id));
        }
    }
    
    findPath(fromId, toId) {
        // Простой поиск в ширину для направленного графа
        if (!this.graphData || fromId === toId) return [fromId];
        
        const visited = new Set();
        const queue = [[fromId]];
        
        while (queue.length > 0) {
            const path = queue.shift();
            const current = path[path.length - 1];
            
            if (visited.has(current)) continue;
            visited.add(current);
            
            if (current === toId) return path;
            
            // Находим соседей
            const neighbors = this.graphData.edges
                .filter(e => e.source === current)
                .map(e => e.target);
                
            neighbors.forEach(neighbor => {
                if (!visited.has(neighbor)) {
                    queue.push([...path, neighbor]);
                }
            });
        }
        
        return []; // Путь не найден
    }
    
    // Вспомогательные методы для drag & drop
    dragStarted(event, d) {
        if (!event.active) this.simulation.alphaTarget(0.3).restart();
        d.fx = d.x;
        d.fy = d.y;
    }
    
    dragged(event, d) {
        d.fx = event.x;
        d.fy = event.y;
    }
    
    dragEnded(event, d) {
        if (!event.active) this.simulation.alphaTarget(0);
        d.fx = null;
        d.fy = null;
    }
    
    // Утилиты
    truncateText(text, maxLength) {
        return text.length > maxLength ? text.substring(0, maxLength) + '...' : text;
    }
    
    updateStats(stats) {
        const totalSectionsEl = document.getElementById('total-sections');
        const totalEdgesEl = document.getElementById('total-edges');
        
        if (totalSectionsEl) {
            totalSectionsEl.textContent = stats.total_sections;
        }
        if (totalEdgesEl) {
            totalEdgesEl.textContent = stats.nodes + stats.edges;
        }
    }
    
    updateVisibleStats(data) {
        const visibleNodesEl = document.getElementById('visible-nodes');
        const visibleEdgesEl = document.getElementById('visible-edges');
        
        if (visibleNodesEl) {
            visibleNodesEl.textContent = data.nodes.length;
        }
        if (visibleEdgesEl) {
            visibleEdgesEl.textContent = data.edges.length;
        }
    }
    
    enableControls() {
        const levelFilter = document.getElementById('level-filter');
        if (levelFilter) {
            levelFilter.disabled = false;
        }
    }
    
    showLoading(show) {
        const loadingEl = document.getElementById('loading');
        if (loadingEl) {
            loadingEl.style.display = show ? 'block' : 'none';
        }
    }
    
    showMessage(message, type) {
        // Простое уведомление
        const messageEl = document.createElement('div');
        messageEl.className = `message ${type}`;
        messageEl.textContent = message;
        messageEl.style.cssText = `
            position: fixed;
            top: 20px;
            right: 20px;
            padding: 15px;
            border-radius: 5px;
            color: white;
            z-index: 9999;
            max-width: 300px;
        `;
        
        if (type === 'success') messageEl.style.background = '#4CAF50';
        else if (type === 'error') messageEl.style.background = '#f44336';
        else messageEl.style.background = '#2196F3';
        
        document.body.appendChild(messageEl);
        
        setTimeout(() => {
            messageEl.remove();
        }, 3000);
    }
    
    showSavedFiles(savedFiles) {
        // Находим контейнер для информации о файлах или создаем его
        let filesContainer = document.getElementById('saved-files-info');
        if (!filesContainer) {
            // Создаем новый раздел в панели информации
            const infoPanel = document.querySelector('.info-panel');
            if (infoPanel) {
                filesContainer = document.createElement('div');
                filesContainer.id = 'saved-files-info';
                filesContainer.className = 'info-section';
                filesContainer.innerHTML = `
                    <h3>Сохраненные файлы</h3>
                    <div id="files-list"></div>
                `;
                infoPanel.appendChild(filesContainer);
            }
        }
        
        if (filesContainer) {
            const filesList = filesContainer.querySelector('#files-list');
            if (filesList) {
                filesList.innerHTML = savedFiles.map(file => `
                    <div class="saved-file-item" style="margin: 8px 0; padding: 8px; background: #f0f8ff; border-radius: 4px; border-left: 3px solid #667eea;">
                        <strong>${file.name}</strong>
                        <div style="font-size: 12px; color: #666; margin-top: 4px;">
                            ${file.description} • ${this.formatFileSize(file.size)}
                        </div>
                    </div>
                `).join('');
            }
        }
    }
    
    formatFileSize(bytes) {
        if (bytes === 0) return '0 Bytes';
        const k = 1024;
        const sizes = ['Bytes', 'KB', 'MB', 'GB'];
        const i = Math.floor(Math.log(bytes) / Math.log(k));
        return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
    }
    
    updateLevelFilters(levelFilters) {
        const levelFilterSelect = document.getElementById('level-filter');
        
        // Сохраняем текущий выбор
        const currentValue = levelFilterSelect.value;
        
        // Очищаем существующие опции
        levelFilterSelect.innerHTML = '';
        
        // Добавляем новые динамические опции
        levelFilters.forEach(filter => {
            const option = document.createElement('option');
            option.value = filter.value;
            option.textContent = filter.label;
            option.title = filter.description; // Подсказка при наведении
            levelFilterSelect.appendChild(option);
        });
        
        // Восстанавливаем выбор или выбираем подходящее по умолчанию
        if (currentValue && Array.from(levelFilterSelect.options).some(opt => opt.value === currentValue)) {
            levelFilterSelect.value = currentValue;
        } else {
            // Выбираем разумное значение по умолчанию - уровни 1-2 если доступны
            const defaultOptions = ['levels1-2', 'level2', 'level1'];
            let defaultSelected = false;
            
            for (const defaultValue of defaultOptions) {
                if (Array.from(levelFilterSelect.options).some(opt => opt.value === defaultValue)) {
                    levelFilterSelect.value = defaultValue;
                    defaultSelected = true;
                    break;
                }
            }
            
            if (!defaultSelected && levelFilters.length > 0) {
                levelFilterSelect.value = levelFilters[0].value;
            }
        }
        
        console.log(`Обновлены фильтры уровней: ${levelFilters.length} опций`);
    }

    updateLevelFilterSettings(documentLevels) {
        const levelFilter = document.getElementById('level-filter');
        
        if (documentLevels && documentLevels.length > 0) {
            const maxLevel = Math.max(...documentLevels);
            levelFilter.max = maxLevel;
            levelFilter.disabled = false;
            
            // Устанавливаем разумное значение по умолчанию
            const defaultValue = Math.min(1, maxLevel);
            levelFilter.value = defaultValue;
            
            console.log(`Настроены уровни: 1-${maxLevel}, по умолчанию: ${defaultValue}`);
        }
    }
    
    centerOnNode(node) {
        if (!this.svg || !this.zoom) return;
        
        // Получаем размеры SVG
        const rect = this.svg.node().getBoundingClientRect();
        const centerX = rect.width / 2;
        const centerY = rect.height / 2;
        
        // Вычисляем трансформацию для центрирования узла
        const scale = 1.5; // Увеличиваем масштаб
        const transform = d3.zoomIdentity
            .translate(centerX - node.x * scale, centerY - node.y * scale)
            .scale(scale);
        
        // Применяем трансформацию с анимацией
        this.svg.transition()
            .duration(750)
            .call(this.zoom.transform, transform);
    }
    
    initSemanticSettings() {
        // Инициализация модального окна настроек семантики
        const modal = document.getElementById('semantic-modal');
        const btn = document.getElementById('semantic-settings-btn');
        const closeBtn = modal.querySelector('.close');
        const applyBtn = document.getElementById('apply-semantic-settings');
        const reanalyzeBtn = document.getElementById('reanalyze-semantic');
        
        // Элементы настроек
        const thresholdSlider = document.getElementById('semantic-threshold');
        const thresholdValue = document.getElementById('threshold-value');
        const percentileSlider = document.getElementById('semantic-percentile');
        const percentileValue = document.getElementById('percentile-value');
        
        // Обновление отображения значений слайдеров
        thresholdSlider.addEventListener('input', function() {
            thresholdValue.textContent = this.value;
        });
        
        percentileSlider.addEventListener('input', function() {
            percentileValue.textContent = this.value;
        });
        
        // Открытие модального окна
        btn.addEventListener('click', async () => {
            try {
                // Загружаем текущие настройки
                const response = await fetch('/api/semantic_settings');
                const settings = await response.json();
                
                document.getElementById('nvidia-model').value = settings.model;
                document.getElementById('semantic-threshold').value = settings.threshold;
                document.getElementById('semantic-percentile').value = settings.percentile;
                document.getElementById('max-semantic-links').value = settings.max_links;
                
                thresholdValue.textContent = settings.threshold;
                percentileValue.textContent = settings.percentile;
                
                modal.style.display = 'block';
            } catch (error) {
                this.showMessage('Ошибка загрузки настроек: ' + error.message, 'error');
            }
        });
        
        // Закрытие модального окна
        closeBtn.addEventListener('click', () => {
            modal.style.display = 'none';
        });
        
        window.addEventListener('click', (event) => {
            if (event.target == modal) {
                modal.style.display = 'none';
            }
        });
        
        // Применение настроек
        applyBtn.addEventListener('click', async () => {
            try {
                const settings = {
                    use_nvidia: true,
                    model: document.getElementById('nvidia-model').value,
                    threshold: parseFloat(document.getElementById('semantic-threshold').value),
                    percentile: parseInt(document.getElementById('semantic-percentile').value),
                    max_links: parseInt(document.getElementById('max-semantic-links').value)
                };
                
                const response = await fetch('/api/semantic_settings', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify(settings)
                });
                
                const result = await response.json();
                
                if (result.success) {
                    this.showMessage('Настройки применены успешно', 'success');
                    modal.style.display = 'none';
                } else {
                    this.showMessage('Ошибка: ' + result.error, 'error');
                }
                
            } catch (error) {
                this.showMessage('Ошибка применения настроек: ' + error.message, 'error');
            }
        });
        
        // Пересчет семантических связей
        reanalyzeBtn.addEventListener('click', async () => {
            try {
                this.showLoading(true);
                
                const response = await fetch('/api/reanalyze_semantic', {
                    method: 'POST'
                });
                
                const result = await response.json();
                
                if (result.success) {
                    this.showMessage(result.message, 'success');
                    modal.style.display = 'none';
                    
                    // Обновляем визуализацию
                    await this.updateVisualization('levels1-2');
                    
                } else {
                    this.showMessage('Ошибка: ' + result.error, 'error');
                }
                
            } catch (error) {
                this.showMessage('Ошибка пересчета: ' + error.message, 'error');
            } finally {
                this.showLoading(false);
            }
        });
    }
}

// Глобальные функции для взаимодействия
function highlightNode(nodeId) {
    console.log('🔍 Попытка перейти к разделу:', nodeId);
    
    // Проверяем, инициализировано ли приложение
    if (!window.viz) {
        console.error('Приложение не инициализировано. Пытаемся инициализировать...');
        
        // Пробуем инициализировать приложение принудительно
        try {
            window.viz = new DocumentVisualization();
            console.log('Приложение инициализировано принудительно');
        } catch (error) {
            console.error('Ошибка инициализации приложения:', error);
            alert('Ошибка: Не удается инициализировать приложение');
            return;
        }
    }
    
    // Проверяем, загружены ли данные графа
    if (!window.viz.graphData || !window.viz.graphData.nodes) {
        console.error('Данные графа не загружены');
        alert('Документ не загружен. Пожалуйста, загрузите документ сначала.');
        return;
    }
    
    // Ищем узел в текущих данных графа
    const node = window.viz.graphData.nodes.find(n => n.id === nodeId);
    
    if (node) {
        // Узел найден в текущем представлении
        console.log('Узел найден, выделяем:', node.title);
        try {
            window.viz.selectNode(node);
            window.viz.showMessage(`Переход к разделу ${nodeId}`, 'info');
            
            // Центрируем граф на узле
            setTimeout(() => {
                if (window.viz.centerOnNode) {
                    window.viz.centerOnNode(node);
                }
            }, 100);
        } catch (error) {
            console.error('Ошибка при выделении узла:', error);
            alert(`Ошибка при переходе к разделу ${nodeId}`);
        }
    } else {
        // Узел не найден в текущем представлении
        console.log('Узел не найден в текущем фильтре, пытаемся загрузить информацию...');
        
        try {
            // Загружаем информацию о разделе для показа в боковой панели
            window.viz.showSectionInfo(nodeId).then(() => {
                window.viz.showMessage(`Раздел ${nodeId} найден, но не отображается в текущем фильтре`, 'warning');
            }).catch(error => {
                console.error('Ошибка загрузки раздела:', error);
                window.viz.showMessage(`Раздел ${nodeId} не найден в документе`, 'error');
            });
        } catch (error) {
            console.error('Ошибка при вызове showSectionInfo:', error);
            alert(`Раздел ${nodeId} не найден`);
        }
    }
}

// Вспомогательная функция для определения уровня раздела по ID
function getNodeLevel(nodeId) {
    const parts = nodeId.split('.');
    return parts.length;
}

// Инициализация приложения
document.addEventListener('DOMContentLoaded', () => {
    console.log('DOM загружен, инициализируем приложение...');
    
    try {
        window.viz = new DocumentVisualization();
        console.log('DocumentVisualization успешно создан');
        
        // Проверяем, что все необходимые элементы есть на странице
        const requiredElements = ['graph-container', 'section-info', 'level-filter'];
        const missingElements = [];
        
        requiredElements.forEach(id => {
            if (!document.getElementById(id)) {
                missingElements.push(id);
            }
        });
        
        if (missingElements.length > 0) {
            console.warn('Отсутствуют элементы:', missingElements);
        } else {
            console.log('Все необходимые элементы DOM найдены');
        }
        
        // Добавляем обработчик для отладки кликов
        document.addEventListener('click', (event) => {
            if (event.target.classList.contains('reference-item')) {
                console.log('Клик по reference-item:', event.target.textContent);
            }
        });
        
    } catch (error) {
        console.error('Ошибка при инициализации приложения:', error);
        
        // Показываем ошибку пользователю
        const errorDiv = document.createElement('div');
        errorDiv.style.cssText = `
            position: fixed; top: 20px; right: 20px; 
            background: #ff4444; color: white; 
            padding: 15px; border-radius: 5px; 
            z-index: 9999; max-width: 300px;
        `;
        errorDiv.textContent = `Ошибка инициализации: ${error.message}`;
        document.body.appendChild(errorDiv);
    }
});
