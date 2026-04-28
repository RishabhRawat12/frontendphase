from flask import Flask, request, jsonify
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy
from flask_jwt_extended import JWTManager, create_access_token, jwt_required, get_jwt_identity
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import os
from compiler_wrapper import run_compiler

app = Flask(__name__)
CORS(app)

# Security Configuration
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///compiler_web.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['JWT_SECRET_KEY'] = 'aura-secret-key-998811' # Change this in production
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

# Auth Endpoints
@app.route('/api/auth/register', methods=['POST'])
def register():
    data = request.json
    email = data.get('email')
    password = data.get('password')
    username = data.get('username')

    if User.query.filter_by(email=email).first():
        return jsonify({"msg": "Email already exists"}), 400

    hashed_password = generate_password_hash(password)
    new_user = User(email=email, password_hash=hashed_password, username=username)
    db.session.add(new_user)
    db.session.commit()

    access_token = create_access_token(identity=str(new_user.id))
    return jsonify({
        "msg": "User created",
        "access_token": access_token,
        "user": {"email": email, "username": username}
    }), 201

@app.route('/api/auth/login', methods=['POST'])
def login():
    data = request.json
    email = data.get('email')
    password = data.get('password')

    user = User.query.filter_by(email=email).first()
    if user and check_password_hash(user.password_hash, password):
        access_token = create_access_token(identity=str(user.id))
        return jsonify({
            "access_token": access_token,
            "user": {"email": user.email, "username": user.username}
        }), 200

    return jsonify({"msg": "Bad email or password"}), 401

# Endpoints
@app.route('/api/compile', methods=['POST'])
def compile_code():
    data = request.json
    code = data.get('code', '')
    user_id = data.get('user_id') # Optional user link
    
    if not code:
        return jsonify({"error": "No code provided"}), 400
    
    result = run_compiler(code)
    
    # Save to history
    status = "Success" if "error" not in result else "Error"
    history = CompileHistory(source_code=code, status=status, user_id=user_id)
    db.session.add(history)
    db.session.commit()
    
    return jsonify(result)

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
