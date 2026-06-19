import http.server
import socketserver
import json
import os
import sys
import subprocess
import urllib.parse
import sqlite3
import csv
import re
from collections import Counter

# Try importing pandas to support queries, fallback if not available (though it is verified installed)
try:
    import pandas as pd
except ImportError:
    pd = None

PORT = 8000
WORKSPACE_DIR = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(WORKSPACE_DIR, "web")

def load_books():
    books = []
    csv_path = os.path.join(WORKSPACE_DIR, "books.csv")
    if not os.path.exists(csv_path):
        return books
    try:
        with open(csv_path, mode='r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                price_str = row.get('Price', '£0')
                try:
                    price_match = re.search(r'\d+\.\d+|\d+', price_str)
                    price_val = float(price_match.group()) if price_match else 0.0
                except:
                    price_val = 0.0
                
                rating_str = row.get('Rating', 'No Rating')
                rating_map = {'One': 1, 'Two': 2, 'Three': 3, 'Four': 4, 'Five': 5, '1': 1, '2': 2, '3': 3, '4': 4, '5': 5}
                rating_val = rating_map.get(rating_str, 0)
                
                avail_str = row.get('Availability', '0')
                try:
                    avail_val = int(re.search(r'\d+', avail_str).group())
                except:
                    avail_val = 0
                
                books.append({
                    'Title': row.get('Title', ''),
                    'PriceRaw': price_str,
                    'Price': price_val,
                    'AvailabilityRaw': avail_str,
                    'Availability': avail_val,
                    'RatingRaw': rating_str,
                    'Rating': rating_val,
                    'Description': row.get('Description', ''),
                    'Category': row.get('Category', ''),
                    'URL': row.get('URL', '')
                })
    except Exception as e:
        print("Error loading books:", e)
    return books

def get_db_stats():
    db_path = os.path.join(WORKSPACE_DIR, "books.db")
    stats = {"exists": False, "table_count": 0, "columns": []}
    if not os.path.exists(db_path):
        return stats
    stats["exists"] = True
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT count(*) FROM books")
        stats["table_count"] = cursor.fetchone()[0]
        cursor.execute("PRAGMA table_info(books)")
        stats["columns"] = [{"cid": col[0], "name": col[1], "type": col[2]} for col in cursor.fetchall()]
        conn.close()
    except Exception as e:
        stats["error"] = str(e)
    return stats

def get_pandas_queries_results():
    csv_path = os.path.join(WORKSPACE_DIR, "books.csv")
    if not os.path.exists(csv_path) or pd is None:
        return []
    
    try:
        df = pd.read_csv(csv_path, encoding='utf-8')
        df['Price'] = df['Price'].str.replace(r'[^\d.]', '', regex=True).astype(float)
        df['Availability'] = df['Availability'].str.extract(r'(\d+)').astype(int)
        rating_map = {'One': 1, 'Two': 2, 'Three': 3, 'Four': 4, 'Five': 5}
        df['Rating'] = df['Rating'].map(rating_map).fillna(0).astype(int)
    except Exception as e:
        print("Error preprocessing queries:", e)
        return []

    queries = []
    
    def to_html(res, index=True):
        if isinstance(res, pd.DataFrame):
            return res.to_html(classes="query-output-table", index=index, border=0)
        elif isinstance(res, pd.Series):
            return res.to_frame().to_html(classes="query-output-table", index=index, border=0)
        else:
            return f"<div class='query-value'>{res}</div>"

    try:
        # 1. Convert Price
        queries.append({
            "id": 1,
            "title": "Convert Price String to Float",
            "description": "Clean and convert the 'Price' column to numeric float values.",
            "code": "df['Price'] = df['Price'].str.replace('£', '').astype(float)",
            "output": "<div class='query-status success'>Success: Price column loaded as float.</div>"
        })
        
        # 2. Top 5 expensive
        queries.append({
            "id": 2,
            "title": "Top 5 Most Expensive Books",
            "description": "Get the 5 books with the highest prices.",
            "code": "df.nlargest(5, 'Price')[['Title', 'Price']]",
            "output": to_html(df.nlargest(5, 'Price')[['Title', 'Price']], index=False)
        })
        
        # 3. Average price
        queries.append({
            "id": 3,
            "title": "Average Price of All Books",
            "description": "Calculate the mean price across the entire dataset.",
            "code": "df['Price'].mean()",
            "output": f"<div class='query-value'>£{df['Price'].mean():.2f}</div>"
        })
        
        # 4. Count by rating
        queries.append({
            "id": 4,
            "title": "Count of Books by Star Rating",
            "description": "Distribution of book counts across ratings (1-5 stars).",
            "code": "df['Rating'].value_counts().sort_index()",
            "output": to_html(df['Rating'].value_counts().sort_index(), index=True)
        })
        
        # 5. Books per category
        queries.append({
            "id": 5,
            "title": "Number of Books in Each Category",
            "description": "Total book counts grouped by category.",
            "code": "df['Category'].value_counts()",
            "output": to_html(df['Category'].value_counts(), index=True)
        })
        
        # 6. Python in title
        queries.append({
            "id": 6,
            "title": "Books with 'Python' in Title",
            "description": "Find books containing 'Python' (case-insensitive) in their titles.",
            "code": "df[df['Title'].str.contains('python', case=False, na=False)][['Title', 'Category']]",
            "output": to_html(df[df['Title'].str.contains('python', case=False, na=False)][['Title', 'Category']], index=False)
        })
        
        # 7. Books currently in stock
        queries.append({
            "id": 7,
            "title": "Books Currently In Stock",
            "description": "List all books with availability greater than 0.",
            "code": "df[df['Availability'] > 0][['Title', 'Availability']]",
            "output": to_html(df[df['Availability'] > 0][['Title', 'Availability']].head(15), index=False) + "<div class='table-truncation-note'>Showing first 15 records</div>"
        })
        
        # 8. Out of stock books
        queries.append({
            "id": 8,
            "title": "Out-of-Stock Books",
            "description": "List all books with availability equal to 0.",
            "code": "df[df['Availability'] == 0][['Title', 'Availability']]",
            "output": to_html(df[df['Availability'] == 0][['Title', 'Availability']], index=False)
        })
        
        # 9. Missing description count
        queries.append({
            "id": 9,
            "title": "Count of Books Missing Description",
            "description": "Find the count of rows where 'Description' is null or NaN.",
            "code": "df['Description'].isna().sum()",
            "output": f"<div class='query-value'>{df['Description'].isna().sum()}</div>"
        })
        
        # 10. Most common rating
        queries.append({
            "id": 10,
            "title": "Most Common Book Rating",
            "description": "Find the mode of the Rating column.",
            "code": "df['Rating'].mode()[0]",
            "output": f"<div class='query-value'>{df['Rating'].mode()[0]} star(s)</div>"
        })
        
        # 11. Unique categories count
        queries.append({
            "id": 11,
            "title": "Number of Unique Categories",
            "description": "Count how many unique genres/categories exist.",
            "code": "df['Category'].nunique()",
            "output": f"<div class='query-value'>{df['Category'].nunique()}</div>"
        })
        
        # 12. List unique categories
        queries.append({
            "id": 12,
            "title": "List All Unique Categories",
            "description": "Get unique category names.",
            "code": "df['Category'].unique()",
            "output": f"<div class='query-list'><ul>" + "".join([f"<li>{c}</li>" for c in sorted(df['Category'].unique())]) + "</ul></div>"
        })
        
        # 13. Sorted alphabetically
        queries.append({
            "id": 13,
            "title": "First 10 Books Sorted Alphabetically by Title",
            "description": "Sort books alphabetically by title and display the top 10.",
            "code": "df.sort_values('Title')[['Title']].head(10)",
            "output": to_html(df.sort_values('Title')[['Title']].head(10), index=False)
        })
        
        # 14. Longest descriptions
        queries.append({
            "id": 14,
            "title": "Top 5 Books with Longest Descriptions",
            "description": "Sort books by description character count.",
            "code": "df.assign(L=df['Description'].str.len()).nlargest(5, 'L')[['Title', 'L']]",
            "output": to_html(df.assign(L=df['Description'].str.len()).nlargest(5, 'L')[['Title', 'L']].rename(columns={'L': 'Desc Length'}), index=False)
        })
        
        # 15. Cheapest book in each category
        queries.append({
            "id": 15,
            "title": "Cheapest Book in Each Category",
            "description": "Identify the minimum priced book grouped by category.",
            "code": "df.loc[df.groupby('Category')['Price'].idxmin()][['Category', 'Title', 'Price']]",
            "output": to_html(df.loc[df.groupby('Category')['Price'].idxmin()][['Category', 'Title', 'Price']], index=False)
        })
        
        # 16. Top 3 most expensive per category
        queries.append({
            "id": 16,
            "title": "Top 3 Most Expensive Books per Category",
            "description": "Find the three highest-priced books in each category.",
            "code": "df.groupby('Category').apply(lambda x: x.nlargest(3, 'Price'))[['Title', 'Price']].droplevel(0)",
            "output": to_html(df.groupby('Category').apply(lambda x: x.nlargest(3, 'Price'))[['Title', 'Price']].droplevel(0).head(20), index=True) + "<div class='table-truncation-note'>Showing first 20 records</div>"
        })
        
        # 17. Title length > 50
        queries.append({
            "id": 17,
            "title": "Books with Title Length > 50 Characters",
            "description": "Filter books where title length exceeds 50 characters.",
            "code": "df[df['Title'].str.len() > 50][['Title']]",
            "output": to_html(df[df['Title'].str.len() > 50][['Title']], index=False)
        })
        
        # 18. Count expensive (> £40)
        queries.append({
            "id": 18,
            "title": "Count of Expensive Books (Price > £40)",
            "description": "Total count of books costing more than £40.",
            "code": "df['is_expensive'] = df['Price'] > 40; df['is_expensive'].value_counts()",
            "output": to_html((df['Price'] > 40).value_counts().rename("Price > £40"), index=True)
        })
        
        # 19. Average price of expensive books
        queries.append({
            "id": 19,
            "title": "Average Price of Expensive Books",
            "description": "Mean price of books costing more than £40.",
            "code": "df[df['Price'] > 40]['Price'].mean()",
            "output": f"<div class='query-value'>£{df[df['Price'] > 40]['Price'].mean():.2f}</div>"
        })
        
        # 20. Books with 5-star rating
        queries.append({
            "id": 20,
            "title": "Books with a 5-Star Rating",
            "description": "Filter books with a 5-star rating.",
            "code": "df[df['Rating'] == 5][['Title', 'Rating']]",
            "output": to_html(df[df['Rating'] == 5][['Title', 'Rating']].head(15), index=False) + "<div class='table-truncation-note'>Showing first 15 records</div>"
        })
        
        # 21. Multiple copies in stock
        queries.append({
            "id": 21,
            "title": "Books with Multiple Copies in Stock",
            "description": "Filter books where availability is greater than 1.",
            "code": "df[df['Availability'] > 1][['Title', 'Availability']]",
            "output": to_html(df[df['Availability'] > 1][['Title', 'Availability']].head(15), index=False) + "<div class='table-truncation-note'>Showing first 15 records</div>"
        })
        
        # 22. Category with lowest avg price
        queries.append({
            "id": 22,
            "title": "Category with Lowest Average Price",
            "description": "Find the category whose books have the lowest average cost.",
            "code": "avg = df.groupby('Category')['Price'].mean(); avg.idxmin(), avg.min()",
            "output": f"<div class='query-value'>{df.groupby('Category')['Price'].mean().idxmin()} (Average Price: £{df.groupby('Category')['Price'].mean().min():.2f})</div>"
        })
        
        # 23. How many 5-star books
        queries.append({
            "id": 23,
            "title": "Number of Books with 5-Star Rating",
            "description": "Count of books rated 5 stars.",
            "code": "len(df[df['Rating'] == 5])",
            "output": f"<div class='query-value'>{len(df[df['Rating'] == 5])} books</div>"
        })
        
        # 24. 5-star books above £50
        queries.append({
            "id": 24,
            "title": "5-Star Books Priced Above £50",
            "description": "Filter 5-star books costing more than £50.",
            "code": "df[(df['Rating'] == 5) & (df['Price'] > 50)][['Title', 'Price', 'Rating']]",
            "output": to_html(df[(df['Rating'] == 5) & (df['Price'] > 50)][['Title', 'Price', 'Rating']], index=False)
        })
        
        # 25. Avg price of 1-star books
        queries.append({
            "id": 25,
            "title": "Average Price of 1-Star Books",
            "description": "Calculate the mean price of all 1-star rated books.",
            "code": "df[df['Rating'] == 1]['Price'].mean()",
            "output": f"<div class='query-value'>£{df[df['Rating'] == 1]['Price'].mean():.2f}</div>"
        })
        
        # 26. Top 10 categories with most stock
        queries.append({
            "id": 26,
            "title": "Top 10 Categories with Most In-Stock Books",
            "description": "Categories ranked by the sum of available stock in books.",
            "code": "df.groupby('Category')['Availability'].sum().nlargest(10)",
            "output": to_html(df.groupby('Category')['Availability'].sum().nlargest(10), index=True)
        })
        
        # 27. Books out of stock
        queries.append({
            "id": 27,
            "title": "Books Completely Out of Stock",
            "description": "Filter books with 0 copies available.",
            "code": "df[df['Availability'] == 0][['Title', 'Availability']]",
            "output": to_html(df[df['Availability'] == 0][['Title', 'Availability']], index=False)
        })
        
        # 28. Descriptions containing 'mystery'
        queries.append({
            "id": 28,
            "title": "Books with Description Containing 'mystery'",
            "description": "Filter books whose descriptions contain the word 'mystery'.",
            "code": "df[df['Description'].str.contains('mystery', case=False, na=False)][['Title']]",
            "output": to_html(df[df['Description'].str.contains('mystery', case=False, na=False)][['Title']], index=False)
        })
        
        # 29. Highest price book
        queries.append({
            "id": 29,
            "title": "Book with Highest Price in Dataset",
            "description": "Find the single book with the highest price.",
            "code": "df.loc[df['Price'].idxmax()]",
            "output": f"<div class='query-card'><strong>Title:</strong> {df.loc[df['Price'].idxmax()]['Title']}<br><strong>Category:</strong> {df.loc[df['Price'].idxmax()]['Category']}<br><strong>Price:</strong> £{df.loc[df['Price'].idxmax()]['Price']}</div>"
        })
        
        # 30. Lowest price book
        queries.append({
            "id": 30,
            "title": "Book with Lowest Price in Dataset",
            "description": "Find the single book with the lowest price.",
            "code": "df.loc[df['Price'].idxmin()]",
            "output": f"<div class='query-card'><strong>Title:</strong> {df.loc[df['Price'].idxmin()]['Title']}<br><strong>Category:</strong> {df.loc[df['Price'].idxmin()]['Category']}<br><strong>Price:</strong> £{df.loc[df['Price'].idxmin()]['Price']}</div>"
        })
        
        # 31. Books priced exactly £50
        queries.append({
            "id": 31,
            "title": "Number of Books Priced Exactly £50",
            "description": "Count books whose price is exactly 50.00.",
            "code": "len(df[df['Price'] == 50.0])",
            "output": f"<div class='query-value'>{len(df[df['Price'] == 50.0])}</div>"
        })
        
        # 32. Rank books by price within category
        queries.append({
            "id": 32,
            "title": "First 10 Books Ranked by Price Within Category",
            "description": "Rank books within categories by price and show first 10.",
            "code": "df['Rank'] = df.groupby('Category')['Price'].rank(ascending=False, method='min'); df.sort_values(['Category', 'Rank'])[['Category', 'Title', 'Price', 'Rank']].head(10)",
            "output": to_html(df.assign(Rank_by_Price_in_Category=df.groupby('Category')['Price'].rank(ascending=False, method='min')).sort_values(['Category', 'Rank_by_Price_in_Category'])[['Category', 'Title', 'Price', 'Rank_by_Price_in_Category']].head(10), index=False)
        })
        
        # 33. Title starting with 'A'
        queries.append({
            "id": 33,
            "title": "Books with Title Starting with 'A'",
            "description": "Filter books starting with capital letter 'A'.",
            "code": "df[df['Title'].str.startswith('A')][['Title']]",
            "output": to_html(df[df['Title'].str.startswith('A')][['Title']].head(15), index=False) + "<div class='table-truncation-note'>Showing first 15 records</div>"
        })
        
        # 34. Avg title length per category
        queries.append({
            "id": 34,
            "title": "Average Title Length per Category",
            "description": "Calculate average characters in book titles grouped by category.",
            "code": "df.groupby('Category')['Title_Length'].mean()",
            "output": to_html(df.assign(Title_Length=df['Title'].str.len()).groupby('Category')['Title_Length'].mean(), index=True)
        })
        
        # 35. Most common word in titles
        queries.append({
            "id": 35,
            "title": "Most Common Word in All Titles",
            "description": "Count occurrences of all words in titles and find the mode.",
            "code": "words = re.findall(r'\\b\\w+\\b', ' '.join(df['Title']).lower()); Counter(words).most_common(1)",
            "output": f"<div class='query-value'>'{df.assign(all_titles=' '.join(df['Title'].values).lower()).pipe(lambda x: re.findall(r'\\b\\w+\\b', ' '.join(x['Title'].values).lower())).pipe(lambda words: Counter(words).most_common(1))[0][0]}' (Count: {df.assign(all_titles=' '.join(df['Title'].values).lower()).pipe(lambda x: re.findall(r'\\b\\w+\\b', ' '.join(x['Title'].values).lower())).pipe(lambda words: Counter(words).most_common(1))[0][1]} times)</div>"
        })
        
        # 36. Descriptions > 300 chars
        queries.append({
            "id": 36,
            "title": "Books with Descriptions > 300 Characters",
            "description": "Filter books whose descriptions exceed 300 characters.",
            "code": "df[df['Description'].str.len() > 300][['Title']]",
            "output": to_html(df[df['Description'].str.len() > 300][['Title']].head(15), index=False) + "<div class='table-truncation-note'>Showing first 15 records</div>"
        })
        
        # 37. Distribution by rating and category
        queries.append({
            "id": 37,
            "title": "Distribution of Books by Rating and Category",
            "description": "Pivot-like count of books grouped by Category (rows) and Rating (columns).",
            "code": "df.groupby(['Category', 'Rating'])['Title'].count().unstack(fill_value=0)",
            "output": to_html(df.groupby(['Category', 'Rating'])['Title'].count().unstack(fill_value=0).head(15), index=True) + "<div class='table-truncation-note'>Showing first 15 categories</div>"
        })
        
        # 38. Drop duplicates
        queries.append({
            "id": 38,
            "title": "Remove Duplicate Titles",
            "description": "Check number of books after dropping duplicate titles.",
            "code": "df.drop_duplicates(subset='Title', keep='first')",
            "output": f"<div class='query-value'>Original books: {len(df)} | After removing duplicates: {len(df.drop_duplicates(subset='Title', keep='first'))}</div>"
        })
        
        # 39. Books below category avg
        queries.append({
            "id": 39,
            "title": "Books Priced Below Category Average",
            "description": "Filter books costing less than the mean price of their category.",
            "code": "df[df['Price'] < df.groupby('Category')['Price'].transform('mean')][['Title', 'Category', 'Price']]",
            "output": to_html(df[df['Price'] < df.groupby('Category')['Price'].transform('mean')][['Title', 'Category', 'Price']].head(15), index=False) + "<div class='table-truncation-note'>Showing first 15 records</div>"
        })
        
        # 40. Pivot table of avg price per category and rating
        queries.append({
            "id": 40,
            "title": "Pivot Table: Avg Price by Category and Rating",
            "description": "Pivot table representing mean prices across categories and star ratings.",
            "code": "df.pivot_table(values='Price', index='Category', columns='Rating', aggfunc='mean')",
            "output": to_html(df.pivot_table(values='Price', index='Category', columns='Rating', aggfunc='mean').head(15), index=True) + "<div class='table-truncation-note'>Showing first 15 categories</div>"
        })
        
    except Exception as e:
        print("Error compiling query results:", e)
        queries.append({
            "id": 0,
            "title": "Error Executing Pandas Queries",
            "description": "An unexpected error occurred during execution.",
            "code": "N/A",
            "output": f"<div class='query-status error'>Error: {str(e)}</div>"
        })
        
    return queries

class DashboardHTTPRequestHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        # Silence standard HTTP logs in the terminal for clean console experience
        pass
        
    def do_GET(self):
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path
        query_params = urllib.parse.parse_qs(parsed_url.query)
        
        # API Routes
        if path == "/api/status":
            self.handle_api_status()
        elif path == "/api/books":
            self.handle_api_books(query_params)
        elif path == "/api/queries":
            self.handle_api_queries()
        elif path == "/api/scrape":
            self.handle_api_scrape(query_params)
        elif path == "/api/generate_plots":
            self.handle_api_generate_plots()
        elif path == "/api/sql":
            self.handle_api_sql(query_params)
        # Serve local plots directory
        elif path.startswith("/plots/"):
            # Ensure safe path matching inside workspace plots
            rel_path = path.lstrip("/")
            full_path = os.path.join(WORKSPACE_DIR, rel_path)
            if os.path.exists(full_path) and os.path.isfile(full_path) and full_path.endswith((".png", ".jpg")):
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                with open(full_path, "rb") as img:
                    self.wfile.write(img.read())
            else:
                self.send_error(404, "File Not Found")
        # Serve static web frontend
        else:
            if path == "/":
                path = "/index.html"
            
            # Map request path to web/ directory
            local_file = os.path.join(WEB_DIR, path.lstrip("/"))
            if os.path.exists(local_file) and os.path.isfile(local_file):
                self.send_response(200)
                
                # MIME Types
                if local_file.endswith(".html"):
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                elif local_file.endswith(".css"):
                    self.send_header("Content-Type", "text/css; charset=utf-8")
                elif local_file.endswith(".js"):
                    self.send_header("Content-Type", "application/javascript; charset=utf-8")
                elif local_file.endswith(".png"):
                    self.send_header("Content-Type", "image/png")
                elif local_file.endswith(".ico"):
                    self.send_header("Content-Type", "image/x-icon")
                else:
                    self.send_header("Content-Type", "application/octet-stream")
                    
                self.end_headers()
                with open(local_file, "rb") as f:
                    self.wfile.write(f.read())
            else:
                self.send_error(404, "File Not Found")
                
    def handle_api_status(self):
        books = load_books()
        db_stats = get_db_stats()
        
        # Aggregate analytics
        categories = list(set([b['Category'] for b in books if b['Category']]))
        avg_price = 0.0
        if books:
            avg_price = sum([b['Price'] for b in books]) / len(books)
            
        out_of_stock = sum([1 for b in books if b['Availability'] == 0])
        
        # Read list of plot files available
        plots_dir = os.path.join(WORKSPACE_DIR, "plots")
        plots = []
        if os.path.exists(plots_dir):
            plots = [f for f in os.listdir(plots_dir) if f.endswith(".png")]
            plots.sort(key=lambda x: int(x.split('_')[0]) if x.split('_')[0].isdigit() else 999)
            
        response_data = {
            "total_books": len(books),
            "categories_count": len(categories),
            "avg_price": round(avg_price, 2),
            "out_of_stock": out_of_stock,
            "db_stats": db_stats,
            "plots": plots
        }
        
        self.send_json_response(response_data)
        
    def handle_api_books(self, query_params):
        books = load_books()
        
        # Search filter
        search = query_params.get("search", [""])[0].lower()
        if search:
            books = [b for b in books if search in b['Title'].lower() or search in b['Category'].lower() or search in b['Description'].lower()]
            
        # Category filter
        category = query_params.get("category", [""])[0]
        if category:
            books = [b for b in books if b['Category'] == category]
            
        # Rating filter
        rating = query_params.get("rating", [""])[0]
        if rating:
            try:
                rating_val = int(rating)
                books = [b for b in books if b['Rating'] == rating_val]
            except ValueError:
                pass
                
        # Availability filter
        availability = query_params.get("availability", [""])[0]
        if availability:
            if availability == "instock":
                books = [b for b in books if b['Availability'] > 0]
            elif availability == "outofstock":
                books = [b for b in books if b['Availability'] == 0]
                
        # Sorting
        sort_by = query_params.get("sort", ["Title"])[0]
        order = query_params.get("order", ["asc"])[0]
        reverse = (order == "desc")
        
        if sort_by in ["Price", "Availability", "Rating"]:
            books.sort(key=lambda x: x[sort_by], reverse=reverse)
        else:
            books.sort(key=lambda x: x['Title'].lower(), reverse=reverse)
            
        # Pagination
        try:
            page = int(query_params.get("page", [1])[0])
            limit = int(query_params.get("limit", [10])[0])
        except ValueError:
            page = 1
            limit = 10
            
        total_records = len(books)
        start_idx = (page - 1) * limit
        end_idx = start_idx + limit
        paginated_books = books[start_idx:end_idx]
        
        categories = sorted(list(set([b['Category'] for b in load_books() if b['Category']])))
        
        response_data = {
            "total": total_records,
            "page": page,
            "limit": limit,
            "pages": (total_records + limit - 1) // limit,
            "data": paginated_books,
            "categories": categories
        }
        
        self.send_json_response(response_data)
        
    def handle_api_queries(self):
        queries = get_pandas_queries_results()
        self.send_json_response(queries)
        
    def handle_api_scrape(self, query_params):
        try:
            limit_pages = int(query_params.get("pages", [5])[0])
        except ValueError:
            limit_pages = 5
            
        # We will stream the scraping process via Server-Sent Events (SSE)
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.send_header('Cache-Control', 'no-cache')
        self.send_header('Connection', 'keep-alive')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        
        def send_log(msg):
            # Format as SSE event
            payload = f"data: {json.dumps({'message': msg})}\n\n"
            try:
                self.wfile.write(payload.encode('utf-8'))
                self.wfile.flush()
            except Exception as e:
                # Client disconnected
                print("SSE stream closed by client:", e)
                return False
            return True
            
        send_log(f"Initializing book scraping subprocess (Limit pages = {limit_pages})...")
        
        # Modify the Python file path dynamically to pass page limits if necessary
        # But we can also write a temporary environment variable or command-line argument 
        # let's look at BookScraper.py. It has `scrap_all_books(limit_pages=5)` in `if __name__ == "__main__":`
        # We can dynamically run it by modifying it, or calling a short python script that imports and runs it!
        # That is extremely clean. We execute a python one-liner:
        # python -c "import BookScraper; b = BookScraper.scrap_all_books(limit_pages=N); BookScraper.save_to_csv(b); BookScraper.save_to_db(b)"
        
        py_cmd = f"import BookScraper; b = BookScraper.scrap_all_books(limit_pages={limit_pages}); BookScraper.save_to_csv(b); BookScraper.save_to_db(b)"
        
        process = subprocess.Popen(
            [sys.executable, "-c", py_cmd],
            cwd=WORKSPACE_DIR,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1
        )
        
        while True:
            line = process.stdout.readline()
            if not line:
                break
            line_str = line.strip()
            if line_str:
                if not send_log(line_str):
                    process.terminate()
                    return
                    
        process.wait()
        
        if process.returncode == 0:
            send_log("SUCCESS: Book Scraping completed successfully! SQLite database and CSV file updated.")
        else:
            send_log(f"ERROR: Scraping failed with exit code {process.returncode}")
            
    def handle_api_generate_plots(self):
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.send_header('Cache-Control', 'no-cache')
        self.send_header('Connection', 'keep-alive')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        
        def send_log(msg):
            payload = f"data: {json.dumps({'message': msg})}\n\n"
            try:
                self.wfile.write(payload.encode('utf-8'))
                self.wfile.flush()
            except Exception as e:
                print("SSE stream closed by client:", e)
                return False
            return True
            
        send_log("Running 'matplotlib_plots.py' to generate analytical graphs...")
        
        process = subprocess.Popen(
            [sys.executable, "matplotlib_plots.py"],
            cwd=WORKSPACE_DIR,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1
        )
        
        while True:
            line = process.stdout.readline()
            if not line:
                break
            line_str = line.strip()
            if line_str:
                if not send_log(line_str):
                    process.terminate()
                    return
                    
        process.wait()
        
        if process.returncode == 0:
            send_log("SUCCESS: All 10 plots generated and saved into the 'plots' folder.")
        else:
            send_log(f"ERROR: Plot generation failed with exit code {process.returncode}")
    def handle_api_sql(self, query_params):
        sql_query = query_params.get("query", [""])[0].strip()
        if not sql_query:
            self.send_json_response({"error": "No SQL query provided"})
            return
            
        # Strip trailing semicolon to prevent multi-statement syntax errors in sqlite3
        if sql_query.endswith(";"):
            sql_query = sql_query[:-1].strip()
            
        db_path = os.path.join(WORKSPACE_DIR, "books.db")
        if not os.path.exists(db_path):
            self.send_json_response({"error": "Database file does not exist"})
            return
            
        try:
            # Check if query is read-only
            clean_query = sql_query.upper()
            allowed = any(clean_query.startswith(x) for x in ["SELECT", "PRAGMA", "EXPLAIN", "WITH"])
            if not allowed:
                self.send_json_response({"error": "For security reasons, only SELECT, PRAGMA, EXPLAIN, and WITH queries are allowed."})
                return
                
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            cursor.execute(sql_query)
            
            columns = [col[0] for col in cursor.description] if cursor.description else []
            rows = cursor.fetchall()
            conn.close()
            
            self.send_json_response({
                "columns": columns,
                "rows": rows
            })
        except Exception as e:
            self.send_json_response({"error": str(e)})
            
    def send_json_response(self, data):
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode('utf-8'))

def run_server():
    # Make sure web folder exists
    if not os.path.exists(WEB_DIR):
        os.makedirs(WEB_DIR)
        
    handler = DashboardHTTPRequestHandler
    # Allow port reuse to avoid 'address already in use' errors
    socketserver.TCPServer.allow_reuse_address = True
    
    with socketserver.TCPServer(("", PORT), handler) as httpd:
        print(f"==================================================")
        print(f"Book Scraper Web Dashboard running at:")
        print(f"--> http://localhost:{PORT}")
        print(f"==================================================")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nShutting down server...")
            httpd.server_close()

if __name__ == "__main__":
    run_server()
