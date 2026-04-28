from flask import Flask, request, jsonify
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy
from flask_jwt_extended import JWTManager, create_access_token, jwt_required, get_jwt_identity
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
from dotenv import load_dotenv
import os
from compiler_wrapper import run_compiler

load_dotenv()

app = Flask(__name__)
CORS(app)

# Security Configuration
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'sqlite:///compiler_web.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['JWT_SECRET_KEY'] = os.environ.get('JWT_SECRET_KEY', 'aura-secret-key-998811')
app.config['JWT_ACCESS_TOKEN_EXPIRES'] = False

db = SQLAlchemy(app)
jwt = JWTManager(app)

# Models
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(128))
    role = db.Column(db.String(20), default='User')
    history = db.relationship('CompileHistory', backref='user', lazy=True)

class CompileHistory(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    source_code = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20))
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)

class TeamMember(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    role = db.Column(db.String(100), nullable=False)
    contributions = db.Column(db.String(500))

# Initialize Database with Team Data
with app.app_context():
    db.create_all()
    if not TeamMember.query.first():
        members = [
            TeamMember(name="Rishabh Rawat", role="Team Lead & Compiler Engineer", contributions="Compiler Phase Demo, Backend Integration, Lexical/Syntax Logic"),
            TeamMember(name="Yash Rawat", role="Frontend Architect", contributions="Dashboard Optimization, Navbar design, UI Layout systems"),
            TeamMember(name="Pratyush Bisht", role="UI Developer & Animator", contributions="Button Representation, Output Showcase, Visual micro-interactions"),
            TeamMember(name="Shaurya Binjola", role="Workspace Specialist", contributions="Code Editor Integration, Canvas rendering logic, Testing & Validation")
        ]
        db.session.bulk_save_objects(members)
        db.session.commit()

# File system models for frontend file explorer
class Folder(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    parent_id = db.Column(db.Integer, db.ForeignKey('folder.id'), nullable=True)
    children = db.relationship('Folder')

class File(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, default='')
    folder_id = db.Column(db.Integer, db.ForeignKey('folder.id'), nullable=True)

with app.app_context():
    db.create_all()

# Auth Endpoints
@app.route('/api/auth/register', methods=['POST'])
@app.route('/api/auth/signup', methods=['POST'])
def signup():
    data = request.json or {}
    email = data.get('email')
    password = data.get('password')
    username = data.get('username')

    if not email or not password or not username:
        return jsonify({"error": "Username, email, and password are required"}), 400

    if User.query.filter_by(email=email).first():
        return jsonify({"error": "Email already exists"}), 400

    if User.query.filter_by(username=username).first():
        return jsonify({"error": "Username already exists"}), 400

    hashed_password = generate_password_hash(password)
    new_user = User(email=email, password_hash=hashed_password, username=username)
    db.session.add(new_user)
    db.session.commit()

    token = create_access_token(identity=str(new_user.id))
    return jsonify({
        "token": token,
        "user": {"email": email, "username": username}
    }), 201

@app.route('/api/auth/login', methods=['POST'])
def login():
    data = request.json or {}
    email = data.get('email')
    password = data.get('password')

    if not email or not password:
        return jsonify({"error": "Email and password are required"}), 400

    user = User.query.filter_by(email=email).first()
    if user and check_password_hash(user.password_hash, password):
        token = create_access_token(identity=str(user.id))
        return jsonify({
            "token": token,
            "user": {"email": user.email, "username": user.username}
        }), 200

    return jsonify({"error": "Bad email or password"}), 401

# Endpoints
@app.route('/api/compile', methods=['POST'])
@jwt_required(optional=True)
def compile_code():
    data = request.json or {}
    code = data.get('code', '').strip()
    user_identity = get_jwt_identity()
    user_id = int(user_identity) if user_identity and str(user_identity).isdigit() else None

    if not code:
        return jsonify({"error": "No code provided"}), 400

    result = run_compiler(code)
    if isinstance(result, dict):
        if "icg_raw" in result and not result.get("intermediate"):
            result["intermediate"] = result.get("icg_raw") or result.get("icg_optimized") or ""
        elif "icg_optimized" in result and not result.get("intermediate"):
            result["intermediate"] = result.get("icg_optimized")

        if result.get("stdout") and not result.get("compiler_logs"):
            result["compiler_logs"] = result.get("stdout")

    status = "Success" if not result.get("error") else "Error"
    history = CompileHistory(source_code=code, status=status, user_id=user_id)
    db.session.add(history)
    db.session.commit()

    return jsonify(result)


# File system endpoints used by the frontend explorer
def serialize_file(f):
    return {"id": str(f.id), "name": f.name, "content": f.content or "", "folder_id": str(f.folder_id) if f.folder_id else None}

def serialize_folder(f):
    return {"id": str(f.id), "name": f.name, "parent_id": str(f.parent_id) if f.parent_id else None}


@app.route('/api/fs/tree', methods=['GET'])
def fs_tree():
    files = File.query.all()
    folders = Folder.query.all()
    return jsonify({
        "files": [serialize_file(f) for f in files],
        "folders": [serialize_folder(d) for d in folders]
    })


@app.route('/api/fs/file', methods=['POST'])
def fs_create_file():
    data = request.json or {}
    name = data.get('name')
    folder_id = data.get('folder_id')
    if not name:
        return jsonify({"error": "name required"}), 400
    f = File(name=name, content=data.get('content', ''))
    if folder_id:
        try:
            f.folder_id = int(folder_id)
        except:
            pass
    db.session.add(f)
    db.session.commit()
    return jsonify(serialize_file(f)), 201


@app.route('/api/fs/folder', methods=['POST'])
def fs_create_folder():
    data = request.json or {}
    name = data.get('name')
    parent_id = data.get('parent_id')
    if not name:
        return jsonify({"error": "name required"}), 400
    d = Folder(name=name)
    if parent_id:
        try:
            d.parent_id = int(parent_id)
        except:
            pass
    db.session.add(d)
    db.session.commit()
    return jsonify(serialize_folder(d)), 201


@app.route('/api/fs/file/<int:file_id>', methods=['PUT'])
def fs_update_file_content(file_id):
    data = request.json or {}
    f = File.query.get(file_id)
    if not f:
        return jsonify({"error": "file not found"}), 404
    if 'content' in data:
        f.content = data.get('content')
    if 'name' in data:
        f.name = data.get('name')
    db.session.commit()
    return jsonify(serialize_file(f))


@app.route('/api/fs/<string:typ>/<int:obj_id>', methods=['PUT'])
def fs_rename(typ, obj_id):
    data = request.json or {}
    name = data.get('name')
    if not name:
        return jsonify({"error": "name required"}), 400
    if typ == 'file':
        f = File.query.get(obj_id)
        if not f:
            return jsonify({"error": "file not found"}), 404
        f.name = name
        db.session.commit()
        return jsonify(serialize_file(f))
    elif typ == 'folder':
        d = Folder.query.get(obj_id)
        if not d:
            return jsonify({"error": "folder not found"}), 404
        d.name = name
        db.session.commit()
        return jsonify(serialize_folder(d))
    return jsonify({"error": "invalid type"}), 400


@app.route('/api/fs/<string:typ>/<int:obj_id>', methods=['DELETE'])
def fs_delete(typ, obj_id):
    if typ == 'file':
        f = File.query.get(obj_id)
        if not f:
            return jsonify({"error": "file not found"}), 404
        db.session.delete(f)
        db.session.commit()
        return jsonify({"ok": True})
    elif typ == 'folder':
        d = Folder.query.get(obj_id)
        if not d:
            return jsonify({"error": "folder not found"}), 404
        # delete contained files and subfolders (simple cascade)
        File.query.filter_by(folder_id=d.id).delete()
        # remove child folders (one-level) - iterate recursively for deeper trees
        child_folders = Folder.query.filter_by(parent_id=d.id).all()
        for c in child_folders:
            File.query.filter_by(folder_id=c.id).delete()
            db.session.delete(c)
        db.session.delete(d)
        db.session.commit()
        return jsonify({"ok": True})
    return jsonify({"error": "invalid type"}), 400

@app.route('/api/history', methods=['GET'])
@jwt_required(optional=True)
def get_history():
    user_id = get_jwt_identity()
    
    if user_id:
        history = CompileHistory.query.filter_by(user_id=user_id).order_by(CompileHistory.timestamp.desc()).limit(15).all()
    else:
        # Limited history for guests
        history = CompileHistory.query.filter_by(user_id=None).order_by(CompileHistory.timestamp.desc()).limit(5).all()

    return jsonify([{
        "id": h.id,
        "code_preview": h.source_code[:50] + "...",
        "status": h.status,
        "time": h.timestamp.strftime("%Y-%m-%d %H:%M:%S")
    } for h in history])

@app.route('/api/team', methods=['GET'])
def get_team():
    members = TeamMember.query.all()
    return jsonify([{
        "name": m.name,
        "role": m.role,
        "contributions": m.contributions
    } for m in members])

if __name__ == '__main__':
    app.run(debug=True, port=5000)
