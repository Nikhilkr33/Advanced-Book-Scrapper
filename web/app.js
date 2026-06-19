// ==========================================================================
// STATE MANAGEMENT & CONSTANTS
// ==========================================================================
const state = {
    currentTab: 'dashboard',
    theme: 'dark',
    books: {
        data: [],
        total: 0,
        page: 1,
        limit: 25,
        pages: 1,
        search: '',
        category: '',
        rating: '',
        availability: '',
        sortBy: 'Title',
        sortOrder: 'asc'
    },
    queries: [],
    selectedQuery: null,
    plots: []
};

// Tab titles and descriptions
const tabMeta = {
    dashboard: {
        title: "Dashboard Overview",
        subtitle: "Scrape books, run analytics, and view project summaries live."
    },
    books: {
        title: "Books Explorer",
        subtitle: "Inspect, sort, filter, and search the entire scraped CSV dataset."
    },
    plots: {
        title: "Data Visualizations",
        subtitle: "10 analytical charts plotted using Matplotlib."
    },
    queries: {
        title: "Pandas Analytics Queries",
        subtitle: "40 exploratory data analysis queries and Python code snippets."
    },
    sqlite: {
        title: "SQLite Database Inspector",
        subtitle: "Direct read-only access to books.db database schema and tables."
    }
};

// Map number ratings to text representation
const ratingStars = (num) => {
    return '⭐'.repeat(num) + '☆'.repeat(5 - num);
};

// ==========================================================================
// APPLICATION INITIALIZATION
// ==========================================================================
document.addEventListener('DOMContentLoaded', () => {
    initTheme();
    initTabs();
    initScraperControls();
    initBooksTable();
    initQueriesTab();
    initSqlInspector();
    
    // Load initial data
    loadDashboardStats();
    loadBooksData();
    loadQueriesData();
});

// Theme Toggle System
function initTheme() {
    const themeToggle = document.getElementById('theme-toggle');
    const savedTheme = localStorage.getItem('theme') || 'dark';
    
    setTheme(savedTheme);
    
    themeToggle.addEventListener('click', () => {
        const nextTheme = state.theme === 'dark' ? 'light' : 'dark';
        setTheme(nextTheme);
    });
}

function setTheme(theme) {
    state.theme = theme;
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem('theme', theme);
    
    const themeToggleIcon = document.querySelector('#theme-toggle i');
    if (theme === 'light') {
        themeToggleIcon.className = 'fa-solid fa-sun';
    } else {
        themeToggleIcon.className = 'fa-solid fa-moon';
    }
}

// Tab Switching System
function initTabs() {
    const navButtons = document.querySelectorAll('.nav-btn');
    
    navButtons.forEach(btn => {
        btn.addEventListener('click', () => {
            const targetTab = btn.getAttribute('data-tab');
            switchTab(targetTab);
        });
    });
}

function switchTab(tabId) {
    // Update active nav button
    document.querySelectorAll('.nav-btn').forEach(btn => {
        if (btn.getAttribute('data-tab') === tabId) {
            btn.classList.add('active');
        } else {
            btn.classList.remove('active');
        }
    });
    
    // Update active tab pane
    document.querySelectorAll('.tab-pane').forEach(pane => {
        pane.classList.remove('active');
    });
    
    const targetPane = document.getElementById(`pane-${tabId}`);
    if (targetPane) {
        targetPane.classList.add('active');
    }
    
    // Update header title
    const meta = tabMeta[tabId];
    if (meta) {
        document.getElementById('current-tab-title').textContent = meta.title;
        document.getElementById('current-tab-subtitle').textContent = meta.subtitle;
    }
    
    state.currentTab = tabId;
}

// ==========================================================================
// BACKEND STATUS & ANALYTICS LOADING
// ==========================================================================
async function loadDashboardStats() {
    try {
        const response = await fetch('/api/status');
        const data = await response.json();
        
        // Update metric values
        document.getElementById('stat-total-books').textContent = data.total_books;
        document.getElementById('stat-avg-price').textContent = `£${data.avg_price.toFixed(2)}`;
        document.getElementById('stat-categories').textContent = data.categories_count;
        document.getElementById('stat-out-of-stock').textContent = data.out_of_stock;
        
        const outOfStockPct = data.total_books ? Math.round((data.out_of_stock / data.total_books) * 100) : 0;
        document.getElementById('stat-out-of-stock-pct').textContent = `${outOfStockPct}% of books unavailable`;
        
        // Update SQLite meta
        const dbStats = data.db_stats;
        const dbStatusVal = document.getElementById('db-info-exists');
        const dbRecordsVal = document.getElementById('db-info-records');
        const dbSchemaBody = document.getElementById('db-info-schema-body');
        
        if (dbStats && dbStats.exists) {
            dbStatusVal.textContent = "Connected (Online)";
            dbStatusVal.className = "meta-val text-green";
            dbRecordsVal.textContent = `${dbStats.table_count} rows`;
            
            // Populate columns schema
            dbSchemaBody.innerHTML = '';
            if (dbStats.columns && dbStats.columns.length > 0) {
                dbStats.columns.forEach(col => {
                    const tr = document.createElement('tr');
                    tr.innerHTML = `
                        <td>${col.cid}</td>
                        <td class="font-code font-bold">${col.name}</td>
                        <td class="text-muted font-code">${col.type}</td>
                    `;
                    dbSchemaBody.appendChild(tr);
                });
            } else {
                dbSchemaBody.innerHTML = `<tr><td colspan="3" class="table-placeholder">No columns found.</td></tr>`;
            }
        } else {
            dbStatusVal.textContent = "Offline (Not Created)";
            dbStatusVal.className = "meta-val text-red";
            dbRecordsVal.textContent = "-";
            dbSchemaBody.innerHTML = `<tr><td colspan="3" class="table-placeholder">SQLite Database file does not exist. Run scraper first.</td></tr>`;
        }
        
        // Render Matplotlib Plots Grid
        renderPlotsGrid(data.plots);
        
    } catch (error) {
        console.error("Error loading dashboard stats:", error);
    }
}

// Render Plots
function renderPlotsGrid(plotsList) {
    const container = document.getElementById('plots-container');
    if (!plotsList || plotsList.length === 0) {
        container.innerHTML = `<div class="plot-placeholder">No plots generated yet. Click 'Re-generate Plots' in the Dashboard to build visualizations.</div>`;
        return;
    }
    
    container.innerHTML = '';
    plotsList.forEach(filename => {
        // Create title from filename (e.g. 1_avg_price_per_category.png -> 1. Average Price Per Category)
        let displayName = filename.replace('.png', '').replace(/_/g, ' ');
        displayName = displayName.charAt(0).toUpperCase() + displayName.slice(1);
        // Replace first number like "1 " with "1. "
        displayName = displayName.replace(/^(\d+)\s/, '$1. ');
        
        const card = document.createElement('div');
        card.className = 'plot-card glass-panel';
        card.innerHTML = `
            <div class="plot-image-wrapper">
                <img src="/plots/${filename}?t=${new Date().getTime()}" alt="${displayName}" loading="lazy">
            </div>
            <div class="plot-info">
                <h4>${displayName}</h4>
                <p>Matplotlib analytical visualization</p>
            </div>
        `;
        
        card.addEventListener('click', () => openLightbox(`/plots/${filename}`, displayName));
        container.appendChild(card);
    });
}

// Lightbox modal handler
function openLightbox(src, title) {
    const modal = document.getElementById('lightbox-modal');
    const img = document.getElementById('lightbox-image');
    const caption = document.getElementById('lightbox-caption');
    
    img.src = src;
    caption.textContent = title;
    modal.classList.remove('hidden');
    
    // Close button
    document.getElementById('btn-close-lightbox').onclick = closeLightbox;
    modal.onclick = (e) => {
        if (e.target === modal) closeLightbox();
    };
    
    // ESC key close
    document.onkeydown = (e) => {
        if (e.key === "Escape") closeLightbox();
    };
}

function closeLightbox() {
    document.getElementById('lightbox-modal').classList.add('hidden');
    document.onkeydown = null;
}

// ==========================================================================
// LIVE RUNNERS & TERMINAL CONSOLE LOGGING
// ==========================================================================
function initScraperControls() {
    const pagesInput = document.getElementById('input-scrape-pages');
    const pagesLabel = document.getElementById('lbl-scrape-pages');
    
    pagesInput.addEventListener('input', (e) => {
        pagesLabel.textContent = e.target.value;
    });
    
    // Run buttons
    document.getElementById('btn-run-scraper').addEventListener('click', () => {
        runScrapingJob(pagesInput.value);
    });
    document.getElementById('btn-quick-scrape').addEventListener('click', () => {
        switchTab('dashboard');
        runScrapingJob(pagesInput.value);
    });
    
    document.getElementById('btn-run-plots').addEventListener('click', runPlotsJob);
    document.getElementById('btn-refresh-plots').addEventListener('click', () => {
        runPlotsJob();
        switchTab('dashboard');
    });
    
    document.getElementById('btn-clear-logs').addEventListener('click', () => {
        document.getElementById('scraper-console').innerHTML = `<div class="log-line system">Terminal log cleared. Ready.</div>`;
    });
}

function appendTerminalLog(text, type = 'info') {
    const consoleDiv = document.getElementById('scraper-console');
    const line = document.createElement('div');
    line.className = `log-line ${type}`;
    
    // Highlight specific keywords
    let formattedText = text;
    if (text.includes("SUCCESS:")) {
        line.className = "log-line success";
    } else if (text.includes("ERROR:")) {
        line.className = "log-line error";
    } else if (text.includes("Scraping page") || text.includes("Scraping in progress")) {
        line.className = "log-line info";
    }
    
    line.textContent = formattedText;
    consoleDiv.appendChild(line);
    consoleDiv.scrollTop = consoleDiv.scrollHeight;
}

function setRunnerActive(isRunning) {
    const btnScraper = document.getElementById('btn-run-scraper');
    const btnQuickScraper = document.getElementById('btn-quick-scrape');
    const btnPlots = document.getElementById('btn-run-plots');
    const statusBadge = document.getElementById('scraper-status-badge');
    
    if (isRunning) {
        btnScraper.disabled = true;
        btnQuickScraper.disabled = true;
        btnPlots.disabled = true;
        statusBadge.textContent = "Running";
        statusBadge.className = "terminal-status running";
    } else {
        btnScraper.disabled = false;
        btnQuickScraper.disabled = false;
        btnPlots.disabled = false;
        statusBadge.textContent = "Idle";
        statusBadge.className = "terminal-status";
    }
}

function runScrapingJob(pagesCount) {
    setRunnerActive(true);
    appendTerminalLog(`[SYSTEM] Starting live scraper connection for ${pagesCount} pages...`, 'system');
    
    // Setup EventSource listener to listen to streamed outputs
    const source = new EventSource(`/api/scrape?pages=${pagesCount}`);
    
    source.onmessage = (event) => {
        try {
            const data = JSON.parse(event.data);
            const msg = data.message;
            
            if (msg.startsWith("SUCCESS:")) {
                appendTerminalLog(msg, 'success');
                source.close();
                setRunnerActive(false);
                // Refresh data stats
                loadDashboardStats();
                loadBooksData();
                loadQueriesData();
            } else if (msg.startsWith("ERROR:")) {
                appendTerminalLog(msg, 'error');
                source.close();
                setRunnerActive(false);
            } else {
                appendTerminalLog(msg, 'info');
            }
        } catch (e) {
            appendTerminalLog(event.data, 'info');
        }
    };
    
    source.onerror = (err) => {
        appendTerminalLog("[SYSTEM] Connection to scraping server closed/interrupted.", 'warning');
        source.close();
        setRunnerActive(false);
        loadDashboardStats();
        loadBooksData();
    };
}

function runPlotsJob() {
    setRunnerActive(true);
    appendTerminalLog("[SYSTEM] Initiating analytical plots generator...", 'system');
    
    const source = new EventSource(`/api/generate_plots`);
    
    source.onmessage = (event) => {
        try {
            const data = JSON.parse(event.data);
            const msg = data.message;
            
            if (msg.startsWith("SUCCESS:")) {
                appendTerminalLog(msg, 'success');
                source.close();
                setRunnerActive(false);
                loadDashboardStats();
            } else if (msg.startsWith("ERROR:")) {
                appendTerminalLog(msg, 'error');
                source.close();
                setRunnerActive(false);
            } else {
                appendTerminalLog(msg, 'info');
            }
        } catch (e) {
            appendTerminalLog(event.data, 'info');
        }
    };
    
    source.onerror = (err) => {
        appendTerminalLog("[SYSTEM] Connection to plot generator server closed/interrupted.", 'warning');
        source.close();
        setRunnerActive(false);
        loadDashboardStats();
    };
}

// ==========================================================================
// BOOKS EXPLORER (CSV DATA TABLE)
// ==========================================================================
function initBooksTable() {
    // Search listener with debounce
    let debounceTimer;
    document.getElementById('filter-search').addEventListener('input', (e) => {
        clearTimeout(debounceTimer);
        debounceTimer = setTimeout(() => {
            state.books.search = e.target.value;
            state.books.page = 1;
            loadBooksData();
        }, 300);
    });
    
    // Select filter listeners
    document.getElementById('filter-category').addEventListener('change', (e) => {
        state.books.category = e.target.value;
        state.books.page = 1;
        loadBooksData();
    });
    
    document.getElementById('filter-rating').addEventListener('change', (e) => {
        state.books.rating = e.target.value;
        state.books.page = 1;
        loadBooksData();
    });
    
    document.getElementById('filter-availability').addEventListener('change', (e) => {
        state.books.availability = e.target.value;
        state.books.page = 1;
        loadBooksData();
    });
    
    // Reset filters
    document.getElementById('btn-reset-filters').addEventListener('click', () => {
        document.getElementById('filter-search').value = '';
        document.getElementById('filter-category').value = '';
        document.getElementById('filter-rating').value = '';
        document.getElementById('filter-availability').value = '';
        
        state.books.search = '';
        state.books.category = '';
        state.books.rating = '';
        state.books.availability = '';
        state.books.page = 1;
        
        loadBooksData();
    });
    
    // Table Sorting Headers
    const headers = document.querySelectorAll('#books-data-table th.sortable');
    headers.forEach(header => {
        header.addEventListener('click', () => {
            const sortField = header.getAttribute('data-sort');
            
            // Toggle order or set new field
            if (state.books.sortBy === sortField) {
                state.books.sortOrder = state.books.sortOrder === 'asc' ? 'desc' : 'asc';
            } else {
                state.books.sortBy = sortField;
                state.books.sortOrder = 'asc';
            }
            
            // Update sort arrows UI
            headers.forEach(h => {
                h.className = 'sortable';
                h.querySelector('i').className = 'fa-solid fa-sort';
            });
            
            header.className = `sortable ${state.books.sortOrder}`;
            header.querySelector('i').className = state.books.sortOrder === 'asc' ? 'fa-solid fa-sort-up' : 'fa-solid fa-sort-down';
            
            loadBooksData();
        });
    });
    
    // Pagination Controls
    document.getElementById('btn-page-first').addEventListener('click', () => {
        state.books.page = 1;
        loadBooksData();
    });
    
    document.getElementById('btn-page-prev').addEventListener('click', () => {
        if (state.books.page > 1) {
            state.books.page--;
            loadBooksData();
        }
    });
    
    document.getElementById('btn-page-next').addEventListener('click', () => {
        if (state.books.page < state.books.pages) {
            state.books.page++;
            loadBooksData();
        }
    });
    
    document.getElementById('btn-page-last').addEventListener('click', () => {
        state.books.page = state.books.pages;
        loadBooksData();
    });
    
    // Limit Per Page
    document.getElementById('select-page-limit').addEventListener('change', (e) => {
        state.books.limit = parseInt(e.target.value);
        state.books.page = 1;
        loadBooksData();
    });
    
    // Drawer Closing
    document.getElementById('btn-close-drawer').addEventListener('click', closeDetailsDrawer);
    document.getElementById('book-details-drawer').addEventListener('click', (e) => {
        if (e.target.id === 'book-details-drawer') closeDetailsDrawer();
    });
}

async function loadBooksData() {
    const tableBody = document.getElementById('books-table-body');
    tableBody.innerHTML = `<tr><td colspan="6" class="table-loading"><i class="fa-solid fa-spinner fa-spin"></i> Filtering records...</td></tr>`;
    
    // Construct query parameters
    const params = new URLSearchParams({
        page: state.books.page,
        limit: state.books.limit,
        search: state.books.search,
        category: state.books.category,
        rating: state.books.rating,
        availability: state.books.availability,
        sort: state.books.sortBy,
        order: state.books.sortOrder
    });
    
    try {
        const response = await fetch(`/api/books?${params}`);
        const data = await response.json();
        
        state.books.data = data.data;
        state.books.total = data.total;
        state.books.pages = data.pages;
        
        // Update pagination numbers
        const start = data.total === 0 ? 0 : (data.page - 1) * data.limit + 1;
        const end = Math.min(data.page * data.limit, data.total);
        document.getElementById('pagination-start').textContent = start;
        document.getElementById('pagination-end').textContent = end;
        document.getElementById('pagination-total').textContent = data.total;
        document.getElementById('current-page-num').textContent = data.page;
        document.getElementById('total-page-num').textContent = data.pages;
        
        // Enable/Disable pagination buttons
        document.getElementById('btn-page-first').disabled = (data.page === 1);
        document.getElementById('btn-page-prev').disabled = (data.page === 1);
        document.getElementById('btn-page-next').disabled = (data.page === data.pages || data.pages === 0);
        document.getElementById('btn-page-last').disabled = (data.page === data.pages || data.pages === 0);
        
        // Render Category Filter options
        renderCategoryFilter(data.categories);
        
        // Populate Table rows
        tableBody.innerHTML = '';
        if (data.data.length === 0) {
            tableBody.innerHTML = `<tr><td colspan="6" class="table-placeholder">No matching books found. Try adjusting filters.</td></tr>`;
            return;
        }
        
        data.data.forEach((book, idx) => {
            const tr = document.createElement('tr');
            
            const isAvailable = book.Availability > 0;
            const stockBadge = isAvailable 
                ? `<span class="stock-dot available"></span>In Stock (${book.Availability})` 
                : `<span class="stock-dot out"></span>Out of Stock`;
                
            tr.innerHTML = `
                <td class="font-bold">${book.Title}</td>
                <td><span class="badge info">${book.Category}</span></td>
                <td><strong class="text-green">${book.PriceRaw}</strong></td>
                <td><span class="stars-wrapper">${ratingStars(book.Rating)}</span></td>
                <td>${stockBadge}</td>
                <td>
                    <button class="btn btn-outline btn-inspect" data-index="${idx}">
                        <i class="fa-solid fa-eye"></i> View
                    </button>
                </td>
            `;
            
            // Attach view listener
            tr.querySelector('.btn-inspect').addEventListener('click', () => {
                openDetailsDrawer(book);
            });
            
            tableBody.appendChild(tr);
        });
    } catch (error) {
        console.error("Error loading books data:", error);
        tableBody.innerHTML = `<tr><td colspan="6" class="table-placeholder text-red">Failed to read dataset from CSV file.</td></tr>`;
    }
}

function renderCategoryFilter(categoriesList) {
    const select = document.getElementById('filter-category');
    // Store currently selected category
    const currentVal = select.value;
    
    // Clear and restore first item
    select.innerHTML = '<option value="">All Categories</option>';
    
    categoriesList.forEach(cat => {
        const option = document.createElement('option');
        option.value = cat;
        option.textContent = cat;
        select.appendChild(option);
    });
    
    // Restore selection
    if (categoriesList.includes(currentVal)) {
        select.value = currentVal;
    }
}

// Drawer Controller
function openDetailsDrawer(book) {
    const drawer = document.getElementById('book-details-drawer');
    const content = document.getElementById('book-drawer-content');
    
    content.innerHTML = `
        <h3 class="detail-item-title">${book.Title}</h3>
        
        <div class="detail-item-meta">
            <span class="badge primary">${book.Category}</span>
            <span class="stars-wrapper">${ratingStars(book.Rating)} (${book.RatingRaw} Rating)</span>
        </div>
        
        <div class="info-list" style="margin-top: 15px;">
            <div class="info-item">
                <span class="info-label">Book Price</span>
                <span class="info-value detail-item-price">${book.PriceRaw}</span>
            </div>
            <div class="info-item">
                <span class="info-label">Inventory Status</span>
                <span class="info-value font-bold ${book.Availability > 0 ? 'text-green' : 'text-red'}">
                    ${book.Availability > 0 ? `Available (${book.Availability} copies)` : 'Out of Stock'}
                </span>
            </div>
            <div class="info-item" style="border: none;">
                <span class="info-label">Original Source Link</span>
                <span class="info-value"><a href="${book.URL}" target="_blank" class="accent-link">Target Page <i class="fa-solid fa-arrow-up-right-from-square"></i></a></span>
            </div>
        </div>
        
        <div>
            <h4 class="detail-item-desc-title">Product Description</h4>
            <div class="detail-item-desc">${book.Description}</div>
        </div>
    `;
    
    drawer.classList.remove('hidden');
}

function closeDetailsDrawer() {
    document.getElementById('book-details-drawer').classList.add('hidden');
}

// ==========================================================================
// PANDAS QUERY INSPECTOR (40 QUERIES)
// ==========================================================================
function initQueriesTab() {
    // Search queries input
    document.getElementById('query-search').addEventListener('input', (e) => {
        renderQueriesList(e.target.value);
    });
    
    // Copy code button
    document.getElementById('btn-copy-query-code').addEventListener('click', () => {
        if (!state.selectedQuery) return;
        
        const codeText = state.selectedQuery.code;
        navigator.clipboard.writeText(codeText).then(() => {
            const copyBtn = document.getElementById('btn-copy-query-code');
            copyBtn.innerHTML = `<i class="fa-solid fa-check"></i> Copied!`;
            setTimeout(() => {
                copyBtn.innerHTML = `<i class="fa-regular fa-copy"></i> Copy`;
            }, 2000);
        });
    });
}

async function loadQueriesData() {
    try {
        const response = await fetch('/api/queries');
        const data = await response.json();
        
        state.queries = data;
        renderQueriesList();
    } catch (error) {
        console.error("Error loading queries:", error);
    }
}

function renderQueriesList(filterText = '') {
    const listContainer = document.getElementById('queries-list-items');
    listContainer.innerHTML = '';
    
    const searchVal = filterText.toLowerCase();
    
    const filtered = state.queries.filter(q => 
        q.title.toLowerCase().includes(searchVal) || 
        q.description.toLowerCase().includes(searchVal) ||
        `q${q.id}`.includes(searchVal) ||
        String(q.id).includes(searchVal)
    );
    
    if (filtered.length === 0) {
        listContainer.innerHTML = `<div class="table-placeholder">No queries found.</div>`;
        return;
    }
    
    filtered.forEach(query => {
        const item = document.createElement('button');
        item.className = 'query-list-item';
        if (state.selectedQuery && state.selectedQuery.id === query.id) {
            item.classList.add('active');
        }
        
        item.innerHTML = `
            <span>Query #${query.id}</span>
            <h5>${query.title}</h5>
        `;
        
        item.addEventListener('click', () => {
            // Select item
            document.querySelectorAll('.query-list-item').forEach(el => el.classList.remove('active'));
            item.classList.add('active');
            
            showQueryDetails(query);
        });
        
        listContainer.appendChild(item);
    });
}

function showQueryDetails(query) {
    state.selectedQuery = query;
    
    document.getElementById('query-viewer-empty').classList.add('hidden');
    
    const detailsWrapper = document.getElementById('query-viewer-details');
    detailsWrapper.classList.remove('hidden');
    
    document.getElementById('view-query-id').textContent = `Query #${query.id}`;
    document.getElementById('view-query-title').textContent = query.title;
    document.getElementById('view-query-desc').textContent = query.description;
    
    const codePre = document.getElementById('view-query-code');
    codePre.textContent = query.code;
    
    const outputBox = document.getElementById('view-query-output');
    outputBox.innerHTML = query.output;
}

// ==========================================================================
// SQL INTERACTIVE INSPECTOR
// ==========================================================================
function initSqlInspector() {
    const inputQuery = document.getElementById('sql-input-query');
    
    // Set default query placeholder template
    inputQuery.value = "SELECT title, price, rating, category FROM books WHERE rating = 'Five' AND price LIKE '%50%' LIMIT 5;";
    
    document.getElementById('btn-run-sql').addEventListener('click', runSqlQuery);
    
    document.getElementById('btn-reset-sql').addEventListener('click', () => {
        inputQuery.value = "SELECT * FROM books LIMIT 10;";
        document.getElementById('sql-output-error').classList.add('hidden');
        document.getElementById('sql-result-table').classList.remove('hidden');
        document.getElementById('sql-result-header').innerHTML = '<th>Result columns will display here</th>';
        document.getElementById('sql-result-body').innerHTML = '<tr><td class="table-placeholder">SQL Console reset. Enter a query and run.</td></tr>';
    });
}

async function runSqlQuery() {
    const query = document.getElementById('sql-input-query').value.trim();
    const errorBox = document.getElementById('sql-output-error');
    const tableHeader = document.getElementById('sql-result-header');
    const tableBody = document.getElementById('sql-result-body');
    const table = document.getElementById('sql-result-table');
    
    if (!query) {
        errorBox.textContent = "Please input a valid SQL command first.";
        errorBox.classList.remove('hidden');
        return;
    }
    
    // Loading state
    errorBox.classList.add('hidden');
    tableBody.innerHTML = `<tr><td class="table-loading"><i class="fa-solid fa-circle-notch fa-spin"></i> Executing statement against books.db...</td></tr>`;
    
    try {
        const response = await fetch(`/api/sql?query=${encodeURIComponent(query)}`);
        const result = await response.json();
        
        if (result.error) {
            errorBox.textContent = `SQLite Error: ${result.error}`;
            errorBox.classList.remove('hidden');
            tableBody.innerHTML = `<tr><td class="table-placeholder text-red">Statement execution failed. Check console error logs.</td></tr>`;
            tableHeader.innerHTML = '<th>Error output</th>';
            return;
        }
        
        // Build table headers
        tableHeader.innerHTML = '';
        if (result.columns.length === 0) {
            tableHeader.innerHTML = '<th>Success info</th>';
            tableBody.innerHTML = `<tr><td class="table-placeholder text-green">Query executed successfully, but returned 0 columns.</td></tr>`;
            return;
        }
        
        result.columns.forEach(colName => {
            const th = document.createElement('th');
            th.textContent = colName;
            tableHeader.appendChild(th);
        });
        
        // Build rows
        tableBody.innerHTML = '';
        if (result.rows.length === 0) {
            tableBody.innerHTML = `<tr><td colspan="${result.columns.length}" class="table-placeholder">0 rows returned matching the criteria.</td></tr>`;
            return;
        }
        
        result.rows.forEach(row => {
            const tr = document.createElement('tr');
            row.forEach(val => {
                const td = document.createElement('td');
                td.textContent = val !== null ? val : 'NULL';
                tr.appendChild(td);
            });
            tableBody.appendChild(tr);
        });
        
    } catch (e) {
        errorBox.textContent = `Server Request Error: ${e.message}`;
        errorBox.classList.remove('hidden');
        tableBody.innerHTML = `<tr><td class="table-placeholder text-red">Failed to contact the backend service.</td></tr>`;
    }
}
