import sqlite3
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from flask_socketio import SocketIO, send, emit, join_room, leave_room
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config['SECRET_KEY'] = 'my_secret_key'
socketio = SocketIO(app, cors_allowed_origins="*")

def get_db_connection():
    conn = sqlite3.connect('chat.db', timeout=20)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    conn.execute('CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL, password TEXT NOT NULL)')
    conn.execute('''CREATE TABLE IF NOT EXISTS messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sender TEXT NOT NULL,
        receiver TEXT NOT NULL,
        text TEXT NOT NULL,
        timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
    )''')
    conn.commit()
    conn.close()

init_db()

active_users = {}

@app.route('/')
def index():
    if 'username' not in session:
        return redirect(url_for('login'))
    
    conn = get_db_connection()
    users = conn.execute('SELECT username FROM users ORDER BY username').fetchall()
    conn.close()
    
    registered_users = [u['username'] for u in users]
    
    return render_template('index.html', username=session['username'], registered_users=registered_users)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        
        if not username or not password:
            flash('Username and password are required')
            return redirect(url_for('register'))
            
        hash_pass = generate_password_hash(password)
        conn = get_db_connection()
        try:
            conn.execute('INSERT INTO users (username, password) VALUES (?, ?)', (username, hash_pass))
            conn.commit()
            flash('Registration successful. Please login.')
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash('Username already exists.')
        finally:
            conn.close()
            
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        
        conn = get_db_connection()
        user = conn.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
        conn.close()
        
        if user and check_password_hash(user['password'], password):
            session['username'] = user['username']
            return redirect(url_for('index'))
        else:
            flash('Invalid username or password')
            
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.pop('username', None)
    return redirect(url_for('login'))

@app.route('/history/<other_user>')
def get_history(other_user):
    if 'username' not in session:
        return {'error': 'not logged in'}, 401
    
    current_user = session['username']
    conn = get_db_connection()
    messages = conn.execute('''
        SELECT sender, receiver, text, timestamp 
        FROM messages 
        WHERE (sender = ? AND receiver = ?) OR (sender = ? AND receiver = ?)
        ORDER BY timestamp ASC
    ''', (current_user, other_user, other_user, current_user)).fetchall()
    conn.close()
    
    return jsonify({'messages': [dict(m) for m in messages]})

@socketio.on('connect')
def handle_connect():
    username = session.get('username')
    if username:
        join_room(username)
        active_users[username] = True
        emit('user_status', {'username': username, 'status': 'online'}, broadcast=True)
        # Inform the newly connected user about already online users
        for u in active_users:
            if u != username:
                emit('user_status', {'username': u, 'status': 'online'})
        
        send({'type': 'system', 'text': f'{username} has joined the chat'}, broadcast=True)

@socketio.on('disconnect')
def handle_disconnect():
    username = session.get('username')
    if username:
        leave_room(username)
        # Wait before deleting to prevent rapid refresh dropping status, but keep it simple
        if username in active_users:
            del active_users[username]
        emit('user_status', {'username': username, 'status': 'offline'}, broadcast=True)
        send({'type': 'system', 'text': f'{username} has left the chat'}, broadcast=True)

@socketio.on('message')
def handle_message(msg):
    # Keep global message for backwards compatibility or general broadcasts if needed
    username = session.get('username')
    if username:
        text = msg.get('text', '') if isinstance(msg, dict) else msg
        if text:
            send({'type': 'chat', 'username': username, 'text': text}, broadcast=True)

@socketio.on('private_message')
def handle_private_message(data):
    sender = session.get('username')
    receiver = data.get('to')
    text = data.get('text')
    
    if sender and receiver and text:
        conn = get_db_connection()
        conn.execute('INSERT INTO messages (sender, receiver, text) VALUES (?, ?, ?)', (sender, receiver, text))
        conn.commit()
        conn.close()
        
        msg = {
            'type': 'private',
            'sender': sender,
            'receiver': receiver,
            'text': text
        }
        
        # Send to the receiver's room
        emit('private_message', msg, room=receiver)
            
        # Send to the sender's room as well
        if sender != receiver:
            emit('private_message', msg, room=sender)

@app.errorhandler(Exception)
def handle_exception(e):
    import traceback
    with open('error.log', 'w') as f:
        f.write(traceback.format_exc())
    from werkzeug.exceptions import HTTPException
    if isinstance(e, HTTPException):
        return e
    return "Error", 500

if __name__ == '__main__':
    socketio.run(app, debug=True)
