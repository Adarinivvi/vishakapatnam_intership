import os
import sqlite3
import uuid
from flask import Flask, render_template, request, jsonify, session, redirect, url_for
from werkzeug.security import generate_password_hash, check_password_hash

# Initialize Flask application
app = Flask(__name__)

# Secret key required for session management
app.secret_key = 'super_secret_library_key_vsp2026'

# Absolute path for the database file
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.path.join(BASE_DIR, 'database.db')

# Paths for uploaded files
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'static', 'uploads')
COVERS_FOLDER = os.path.join(UPLOAD_FOLDER, 'covers')
PDFS_FOLDER = os.path.join(UPLOAD_FOLDER, 'pdfs')

# Ensure upload directories exist
os.makedirs(COVERS_FOLDER, exist_ok=True)
os.makedirs(PDFS_FOLDER, exist_ok=True)

# ==========================================
# Database Connection & Initialization
# ==========================================
def get_db():
    """
    Establishes and returns a database connection.
    Configures Row factory to allow accessing columns by name.
    Enforces foreign key constraints.
    """
    db = sqlite3.connect(DATABASE)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db

def init_db():
    """
    Creates tables if they don't already exist and inserts default books.
    """
    conn = get_db()
    cursor = conn.cursor()
    
    # Create user table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fullname TEXT NOT NULL,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    ''')
    
    # Create admin table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS admins (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fullname TEXT NOT NULL,
            adminname TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            librarykey TEXT NOT NULL
        )
    ''')
    
    # Create books table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS books (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            author TEXT NOT NULL,
            publisher TEXT,
            category TEXT,
            rating REAL,
            description TEXT,
            cover_image TEXT,
            pdf_file TEXT
        )
    ''')
    
    # Create wishlist table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS wishlist (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            book_title TEXT NOT NULL,
            book_author TEXT NOT NULL,
            book_rating REAL,
            book_image TEXT,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        )
    ''')
    
    # Insert default books if table is empty
    cursor.execute("SELECT COUNT(*) FROM books")
    if cursor.fetchone()[0] == 0:
        default_books = [
            ("Python Programming", "John Smith", "TechPress", "Programming", 4.8, "Learn Python programming from scratch.", None, None),
            ("Data Structures", "David Miller", "Academic Press", "Programming", 4.7, "Master arrays, linked lists, trees, and graphs.", None, None),
            ("Computer Networks", "Tanenbaum", "Pearson", "Networks", 4.9, "The classic textbook on computer networking.", None, None),
            ("Database Management", "Elmasri", "Pearson", "Database", 4.6, "Fundamental concepts of database systems.", None, None)
        ]
        cursor.executemany(
            """INSERT INTO books (title, author, publisher, category, rating, description, cover_image, pdf_file)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            default_books
        )
    
    conn.commit()
    conn.close()

# Initialize the database tables on startup
init_db()



# ==========================================
# Routes: Home and Authentication Page
# ==========================================
@app.route('/')
def home():
    """
    Renders the login/welcome page.
    If the user is already logged in, redirect them directly to their dashboard.
    """
    if 'role' in session:
        if session['role'] == 'admin':
            return redirect(url_for('admin_dashboard'))
        elif session['role'] == 'user':
            return redirect(url_for('user_dashboard'))
    return render_template('login.html')


# ==========================================
# Routes: Dashboards (Protected)
# ==========================================
@app.route('/user-dashboard')
def user_dashboard():
    """
    Renders the user dashboard if session role is 'user'.
    Otherwise redirects back to the login page.
    """
    if 'role' not in session or session['role'] != 'user':
        return redirect(url_for('home'))
        
    user_id = session.get('user_id')
    conn = get_db()
    cursor = conn.cursor()
    
    # Fetch wishlist items for this user
    cursor.execute("SELECT * FROM wishlist WHERE user_id = ?", (user_id,))
    wishlist_books = cursor.fetchall()
    
    # Fetch list of wishlisted titles to highlight heart icons on home page
    cursor.execute("SELECT book_title FROM wishlist WHERE user_id = ?", (user_id,))
    wishlisted_titles = [row['book_title'] for row in cursor.fetchall()]
    
    # Fetch all books in database
    cursor.execute("SELECT * FROM books")
    books = cursor.fetchall()
    
    conn.close()
    
    return render_template('user_dashboard.html', 
                           fullname=session.get('fullname'), 
                           username=session.get('username'),
                           books=books,
                           wishlist_books=wishlist_books,
                           wishlisted_titles=wishlisted_titles)


@app.route('/admin-dashboard')
def admin_dashboard():
    """
    Renders the admin dashboard if session role is 'admin'.
    Otherwise redirects back to the login page.
    """
    if 'role' not in session or session['role'] != 'admin':
        return redirect(url_for('home'))
        
    conn = get_db()
    cursor = conn.cursor()
    
    # Fetch all books
    cursor.execute("SELECT * FROM books")
    books = cursor.fetchall()
    
    # Fetch all users
    cursor.execute("SELECT id, fullname, username FROM users")
    users = cursor.fetchall()
    
    # Fetch stats counts
    cursor.execute("SELECT COUNT(*) FROM books")
    total_books = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM users")
    total_users = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM wishlist")
    total_wishlist = cursor.fetchone()[0]
    
    # Set default static mockup for books issued if not handled in db schema
    total_issued = 75
    
    conn.close()
    
    return render_template('admin_dashboard.html', 
                           fullname=session.get('fullname'), 
                           adminname=session.get('username'),
                           books=books,
                           users=users,
                           total_books=total_books,
                           total_users=total_users,
                           total_wishlist=total_wishlist,
                           total_issued=total_issued)


# ==========================================
# Routes: Registration Endpoints
# ==========================================
@app.route('/register-user', methods=['POST'])
def register_user():
    """
    Registers a normal user. Hashes the password before storing.
    """
    try:
        data = request.get_json()
        if not data:
            return "Invalid JSON input data", 400

        fullname = data.get('fullname')
        username = data.get('username')
        password = data.get('password')

        if not fullname or not username or not password:
            return "All fields (Full Name, User ID, Password) are required", 400

        conn = get_db()
        cursor = conn.cursor()

        # Check if username exists
        cursor.execute("SELECT * FROM users WHERE username = ?", (username,))
        if cursor.fetchone():
            conn.close()
            return "Username Already Exists"

        # Hash the password and insert user details
        hashed_password = generate_password_hash(password)
        cursor.execute(
            "INSERT INTO users (fullname, username, password) VALUES (?, ?, ?)",
            (fullname, username, hashed_password)
        )
        conn.commit()
        conn.close()

        return "User Registered Successfully"
    except Exception as e:
        return f"Database error: {str(e)}", 500


@app.route('/register-admin', methods=['POST'])
def register_admin():
    """
    Registers an administrator. Validates the library key before registration.
    """
    try:
        data = request.get_json()
        if not data:
            return "Invalid JSON input data", 400

        fullname = data.get('fullname')
        adminname = data.get('adminname')
        password = data.get('password')
        librarykey = data.get('libraryKey')

        if not fullname or not adminname or not password or not librarykey:
            return "All fields (Full Name, Admin ID, Password, Library Key) are required", 400

        # Validate the library key
        if librarykey != "VSP2026LIB":
            return "Invalid Library Key", 400

        conn = get_db()
        cursor = conn.cursor()

        # Check if adminname already exists
        cursor.execute("SELECT * FROM admins WHERE adminname = ?", (adminname,))
        if cursor.fetchone():
            conn.close()
            return "Admin Already Exists"

        # Hash the password and insert admin details
        hashed_password = generate_password_hash(password)
        cursor.execute(
            "INSERT INTO admins (fullname, adminname, password, librarykey) VALUES (?, ?, ?, ?)",
            (fullname, adminname, hashed_password, librarykey)
        )
        conn.commit()
        conn.close()

        return "Admin Registered Successfully"
    except Exception as e:
        return f"Database error: {str(e)}", 500


# ==========================================
# Routes: Login Endpoints
# ==========================================
@app.route('/login-user', methods=['POST'])
def login_user():
    """
    Authenticates a user, hashes verification, and updates user session variables.
    """
    try:
        data = request.get_json()
        if not data:
            return jsonify({"status": "error", "message": "Invalid credentials request"}), 400

        username = data.get('username')
        password = data.get('password')

        if not username or not password:
            return jsonify({"status": "error", "message": "Username and password are required"}), 400

        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE username = ?", (username,))
        user = cursor.fetchone()
        conn.close()

        if user and (check_password_hash(user['password'], password) or user['password'] == password):
            # Establish session variables
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['fullname'] = user['fullname']
            session['role'] = 'user'
            return jsonify({
                "status": "success",
                "redirect": "/user-dashboard"
            })

        return jsonify({
            "status": "error",
            "message": "Invalid Username or Password"
        })
    except Exception as e:
        return jsonify({"status": "error", "message": f"Server error: {str(e)}"}), 500


@app.route('/login-admin', methods=['POST'])
def login_admin():
    """
    Authenticates an administrator, hashes verification, and updates admin session variables.
    """
    try:
        data = request.get_json()
        if not data:
            return jsonify({"status": "error", "message": "Invalid credentials request"}), 400

        adminname = data.get('adminname')
        password = data.get('password')

        if not adminname or not password:
            return jsonify({"status": "error", "message": "Admin Name and password are required"}), 400

        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM admins WHERE adminname = ?", (adminname,))
        admin = cursor.fetchone()
        conn.close()

        if admin and (check_password_hash(admin['password'], password) or admin['password'] == password):
            # Establish session variables
            session['user_id'] = admin['id']
            session['username'] = admin['adminname']
            session['fullname'] = admin['fullname']
            session['role'] = 'admin'
            return jsonify({
                "status": "success",
                "redirect": "/admin-dashboard"
            })

        return jsonify({
            "status": "error",
            "message": "Invalid Admin Name or Password"
        })
    except Exception as e:
        return jsonify({"status": "error", "message": f"Server error: {str(e)}"}), 500


# ==========================================
# Route: Wishlist Management
# ==========================================
@app.route('/add-to-wishlist', methods=['POST'])
def add_to_wishlist():
    """
    Adds a book to the active logged-in user's wishlist in SQLite.
    """
    try:
        if 'role' not in session or session['role'] != 'user':
            return jsonify({"status": "error", "message": "Unauthorized. Please log in as a user."}), 401

        data = request.get_json()
        if not data:
            return jsonify({"status": "error", "message": "Invalid input data"}), 400

        title = data.get('title')
        author = data.get('author')
        rating = data.get('rating')
        image = data.get('image')
        user_id = session.get('user_id')

        if not title:
            return jsonify({"status": "error", "message": "Book title is required"}), 400

        conn = get_db()
        cursor = conn.cursor()

        # Check if the user already wishlisted this book
        cursor.execute("SELECT * FROM wishlist WHERE user_id = ? AND book_title = ?", (user_id, title))
        if cursor.fetchone():
            conn.close()
            return jsonify({"status": "error", "message": "Book is already in your wishlist"}), 400

        cursor.execute(
            "INSERT INTO wishlist (user_id, book_title, book_author, book_rating, book_image) VALUES (?, ?, ?, ?, ?)",
            (user_id, title, author, rating, image)
        )
        conn.commit()
        conn.close()

        return jsonify({"status": "success", "message": "Book added to wishlist successfully!"})
    except Exception as e:
        return jsonify({"status": "error", "message": f"Server error: {str(e)}"}), 500


# ==========================================
# Routes: Book & User Management (Admin)
# ==========================================
@app.route('/add-book', methods=['POST'])
def add_book():
    """
    Registers a new book in the database. Supports cover images and PDF uploads.
    """
    try:
        if 'role' not in session or session['role'] != 'admin':
            return jsonify({"status": "error", "message": "Unauthorized. Admin only."}), 401
        
        # Extracted from multipart Form data
        title = request.form.get('title')
        author = request.form.get('author')
        publisher = request.form.get('publisher')
        category = request.form.get('category')
        rating_val = request.form.get('rating')
        description = request.form.get('description')

        if not title or not author:
            return jsonify({"status": "error", "message": "Book Title and Author are required."}), 400

        try:
            rating = float(rating_val) if rating_val else None
        except ValueError:
            rating = None

        cover_filename = None
        pdf_filename = None

        # Cover image upload handling
        if 'coverImage' in request.files:
            file = request.files['coverImage']
            if file and file.filename != '':
                # Validate size (max 1 MB)
                file.seek(0, os.SEEK_END)
                size = file.tell()
                file.seek(0)
                if size > 1 * 1024 * 1024:
                    return jsonify({"status": "error", "message": "Cover image file exceeds 1 MB."}), 400
                
                ext = os.path.splitext(file.filename)[1]
                unique_name = f"{uuid.uuid4().hex}{ext}"
                file.save(os.path.join(COVERS_FOLDER, unique_name))
                cover_filename = f"/static/uploads/covers/{unique_name}"

        # Book PDF upload handling
        if 'bookPdf' in request.files:
            file = request.files['bookPdf']
            if file and file.filename != '':
                # Validate size (max 50 MB)
                file.seek(0, os.SEEK_END)
                size = file.tell()
                file.seek(0)
                if size > 50 * 1024 * 1024:
                    return jsonify({"status": "error", "message": "Book PDF exceeds 50 MB."}), 400
                
                ext = os.path.splitext(file.filename)[1]
                unique_name = f"{uuid.uuid4().hex}{ext}"
                file.save(os.path.join(PDFS_FOLDER, unique_name))
                pdf_filename = f"/static/uploads/pdfs/{unique_name}"

        conn = get_db()
        cursor = conn.cursor()
        cursor.execute(
            """INSERT INTO books (title, author, publisher, category, rating, description, cover_image, pdf_file)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (title, author, publisher, category, rating, description, cover_filename, pdf_filename)
        )
        conn.commit()
        conn.close()

        return jsonify({"status": "success", "message": "Book added successfully!"})
    except Exception as e:
        return jsonify({"status": "error", "message": f"Server error: {str(e)}"}), 500


@app.route('/delete-book/<int:book_id>', methods=['POST'])
def delete_book(book_id):
    """
    Deletes a book record and clean up associated static files.
    """
    try:
        if 'role' not in session or session['role'] != 'admin':
            return jsonify({"status": "error", "message": "Unauthorized."}), 401
        
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("SELECT cover_image, pdf_file FROM books WHERE id = ?", (book_id,))
        book = cursor.fetchone()
        if book:
            # Delete image cover file from disk
            if book['cover_image']:
                path = os.path.join(BASE_DIR, book['cover_image'].lstrip('/'))
                if os.path.exists(path):
                    try:
                        os.remove(path)
                    except:
                        pass
            # Delete PDF book file from disk
            if book['pdf_file']:
                path = os.path.join(BASE_DIR, book['pdf_file'].lstrip('/'))
                if os.path.exists(path):
                    try:
                        os.remove(path)
                    except:
                        pass

            cursor.execute("DELETE FROM books WHERE id = ?", (book_id,))
            conn.commit()
        conn.close()
        return jsonify({"status": "success", "message": "Book deleted successfully!"})
    except Exception as e:
        return jsonify({"status": "error", "message": f"Server error: {str(e)}"}), 500


@app.route('/edit-book/<int:book_id>', methods=['POST'])
def edit_book(book_id):
    """
    Updates the title, author, and publisher of a book record.
    Admin only.
    """
    try:
        if 'role' not in session or session['role'] != 'admin':
            return jsonify({"status": "error", "message": "Unauthorized."}), 401

        data = request.get_json()
        if not data:
            return jsonify({"status": "error", "message": "Invalid input data."}), 400

        title     = data.get('title', '').strip()
        author    = data.get('author', '').strip()
        publisher = data.get('publisher', '').strip()

        if not title or not author:
            return jsonify({"status": "error", "message": "Book title and author are required."}), 400

        conn = get_db()
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE books SET title = ?, author = ?, publisher = ? WHERE id = ?",
            (title, author, publisher, book_id)
        )
        conn.commit()
        conn.close()

        return jsonify({"status": "success", "message": "Book updated successfully!"})
    except Exception as e:
        return jsonify({"status": "error", "message": f"Server error: {str(e)}"}), 500


@app.route('/delete-user/<int:user_id>', methods=['POST'])
def delete_user(user_id):
    """
    Removes a user from the library database. Wishlist entries cascade.
    """
    try:
        if 'role' not in session or session['role'] != 'admin':
            return jsonify({"status": "error", "message": "Unauthorized."}), 401
        
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM users WHERE id = ?", (user_id,))
        conn.commit()
        conn.close()
        return jsonify({"status": "success", "message": "User removed successfully!"})
    except Exception as e:
        return jsonify({"status": "error", "message": f"Server error: {str(e)}"}), 500


# ==========================================
# Route: Logout
# ==========================================
@app.route('/logout')
def logout():
    """
    Clears the session variables and redirects back to the login page.
    """
    session.clear()
    return redirect(url_for('home'))


# ==========================================
# Start Flask Server
# ==========================================
if __name__ == '__main__':
    app.run(debug=True)