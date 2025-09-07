# app/main.py
import os
from datetime import datetime, timedelta

from dotenv import load_dotenv
from flask import Flask, jsonify, request
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.exc import IntegrityError
from flask_migrate import Migrate
from flask_jwt_extended import (
    JWTManager, create_access_token, jwt_required, get_jwt_identity
)
from passlib.hash import pbkdf2_sha256
from marshmallow import Schema, fields, validate, ValidationError, post_load
from flask_restx import Api, Resource, fields as restx_fields, Namespace

# Load .env
load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), "..", ".env"), override=False)

BASE_DIR = os.path.dirname(os.path.dirname(__file__)) if __name__ != "__main__" else os.path.dirname(__file__)
DB_PATH = os.getenv("DATABASE_URL", f"sqlite:///{os.path.join(BASE_DIR, 'app.db')}")

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = DB_PATH
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["JWT_SECRET_KEY"] = os.getenv("SECRET_KEY", "super-secret-key")
app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(hours=int(os.getenv("JWT_EXPIRES_HOURS", "24")))

db = SQLAlchemy(app)
migrate = Migrate(app, db)
jwt = JWTManager(app)

authorizations = {
    "Bearer": {
        "type": "apiKey",
        "in": "header",
        "name": "Authorization",
        "description": "Add: Bearer <JWT>"
    }
}

api = Api(app, version="1.0", title="Task Management API",
          description="A simple Task Management REST API with Flask",
          authorizations=authorizations,
          security="Bearer",
          doc="/docs")  # Swagger UI at /docs

# --------------------
# Models (SQLAlchemy)
# --------------------
class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    projects = db.relationship("Project", back_populates="owner", cascade="all, delete-orphan")
    tasks = db.relationship("Task", back_populates="assignee", cascade="all, delete-orphan")

    def set_password(self, plain):
        self.password_hash = pbkdf2_sha256.hash(plain)

    def check_password(self, plain):
        return pbkdf2_sha256.verify(plain, self.password_hash)


class Project(db.Model):
    __tablename__ = "projects"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(140), nullable=False)
    description = db.Column(db.Text)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    owner = db.relationship("User", back_populates="projects")
    tasks = db.relationship("Task", back_populates="project", cascade="all, delete-orphan")


class Task(db.Model):
    __tablename__ = "tasks"
    __table_args__ = (
        db.CheckConstraint("status IN ('pending','in_progress','done')", name="ck_task_status"),
    )
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    status = db.Column(db.String(30), nullable=False, default="pending")  # pending, in_progress, done
    due_date = db.Column(db.DateTime, nullable=True)
    project_id = db.Column(db.Integer, db.ForeignKey("projects.id"), nullable=False)
    assignee_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    project = db.relationship("Project", back_populates="tasks")
    assignee = db.relationship("User", back_populates="tasks")


# --------------------
# Schemas (Marshmallow-like)
# --------------------
class UserSchema(Schema):
    id = fields.Int(dump_only=True)
    username = fields.Str(required=True, validate=validate.Length(min=3, max=80))
    email = fields.Email(required=True)
    password = fields.Str(load_only=True, required=True, validate=validate.Length(min=6))
    created_at = fields.DateTime(dump_only=True)

    @post_load
    def make_user(self, data, **kwargs):
        data.pop("password", None)  # don't store raw password
        return data


class ProjectSchema(Schema):
    id = fields.Int(dump_only=True)
    name = fields.Str(required=True, validate=validate.Length(min=1, max=140))
    description = fields.Str(allow_none=True)
    owner_id = fields.Int(dump_only=True)
    created_at = fields.DateTime(dump_only=True)


class TaskSchema(Schema):
    id = fields.Int(dump_only=True)
    title = fields.Str(required=True, validate=validate.Length(min=1, max=200))
    description = fields.Str(allow_none=True)
    status = fields.Str(validate=validate.OneOf(["pending", "in_progress", "done"]), load_default="pending")
    due_date = fields.DateTime(allow_none=True)
    project_id = fields.Int(required=True)
    assignee_id = fields.Int(allow_none=True)
    created_at = fields.DateTime(dump_only=True)


user_schema = UserSchema()
project_schema = ProjectSchema()
task_schema = TaskSchema()
projects_schema = ProjectSchema(many=True)
tasks_schema = TaskSchema(many=True)


# --------------------
# API Namespaces & Models (for Swagger)
# --------------------
auth_ns = Namespace("auth", description="Authentication")
users_ns = Namespace("users", description="User operations")
projects_ns = Namespace("projects", description="Project operations")
tasks_ns = Namespace("tasks", description="Task operations")

api.add_namespace(auth_ns, path="/auth")
api.add_namespace(users_ns, path="/users")
api.add_namespace(projects_ns, path="/projects")
api.add_namespace(tasks_ns, path="/tasks")

# RESTX models for request/response docs
rest_user_reg = auth_ns.model("UserRegister", {
    "username": restx_fields.String(required=True),
    "email": restx_fields.String(required=True),
    "password": restx_fields.String(required=True, description="Min 6 chars")
})
rest_login = auth_ns.model("UserLogin", {
    "username": restx_fields.String(required=False),
    "email": restx_fields.String(required=False),
    "password": restx_fields.String(required=True)
})

rest_project = projects_ns.model("Project", {
    "id": restx_fields.Integer(readOnly=True),
    "name": restx_fields.String(required=True),
    "description": restx_fields.String
})

rest_task = tasks_ns.model("Task", {
    "id": restx_fields.Integer(readOnly=True),
    "title": restx_fields.String(required=True),
    "description": restx_fields.String,
    "status": restx_fields.String(enum=["pending", "in_progress", "done"]),
    "due_date": restx_fields.DateTime,
    "project_id": restx_fields.Integer(required=True),
    "assignee_id": restx_fields.Integer
})


# --------------------
# Error handling helper
# --------------------
@app.errorhandler(ValidationError)
def handle_marshmallow(err):
    return jsonify({"errors": err.messages}), 400


def not_found(msg="Not found"):
    return {"message": msg}, 404


def bad_request(msg="Bad request"):
    return {"message": msg}, 400


@app.errorhandler(IntegrityError)
def handle_integrity_error(err):
    db.session.rollback()
    return jsonify({"message": "database integrity error", "detail": str(err.orig)}), 400


@app.errorhandler(404)
def handle_404(_):
    return jsonify({"message": "resource not found"}), 404


@app.errorhandler(500)
def handle_500(err):
    return jsonify({"message": "internal server error"}), 500


# --------------------
# Auth routes
# --------------------
@auth_ns.route("/register")
class Register(Resource):
    @auth_ns.expect(rest_user_reg)
    def post(self):
        payload = request.get_json() or {}
        try:
            data = user_schema.load(payload)
        except ValidationError as e:
            return e.messages, 400

        username = payload.get("username")
        email = payload.get("email")
        password = payload.get("password")

        if User.query.filter((User.username == username) | (User.email == email)).first():
            return {"message": "username or email already exists"}, 400

        user = User(username=username, email=email)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()

        return {"id": user.id, "username": user.username, "email": user.email}, 201


@auth_ns.route("/login")
class Login(Resource):
    @auth_ns.expect(rest_login)
    def post(self):
        payload = request.get_json() or {}
        password = payload.get("password")
        username = payload.get("username")
        email = payload.get("email")

        if username:
            user = User.query.filter_by(username=username).first()
        elif email:
            user = User.query.filter_by(email=email).first()
        else:
            return {"message": "username or email required"}, 400

        if not user or not user.check_password(password):
            return {"message": "invalid credentials"}, 401

        access_token = create_access_token(identity=user.id)
        return {"access_token": access_token, "user": {"id": user.id, "username": user.username, "email": user.email}}


# --------------------
# User routes (example: list users) - admin style
# --------------------
@users_ns.route("/")
class UsersList(Resource):
    @jwt_required()
    @users_ns.doc(security="Bearer")
    def get(self):
        # simple listing - in prod: restrict to admin
        users = User.query.all()
        return {"users": [{"id": u.id, "username": u.username, "email": u.email} for u in users]}


# --------------------
# Projects CRUD
# --------------------
@projects_ns.route("/")
class ProjectList(Resource):
    @jwt_required()
    @projects_ns.expect(rest_project)
    @projects_ns.doc(security="Bearer")
    def post(self):
        current_user_id = get_jwt_identity()
        payload = request.get_json() or {}
        try:
            validated = project_schema.load(payload)
        except ValidationError as e:
            return e.messages, 400

        proj = Project(name=validated["name"], description=validated.get("description", ""), owner_id=current_user_id)
        db.session.add(proj)
        db.session.commit()
        return project_schema.dump(proj), 201

    def get(self):
        # public listing of projects
        projects = Project.query.all()
        return projects_schema.dump(projects)


@projects_ns.route("/<int:project_id>")
class ProjectItem(Resource):
    def get(self, project_id):
        proj = Project.query.get(project_id)
        if not proj:
            return not_found("Project not found")
        return project_schema.dump(proj)

    @jwt_required()
    @projects_ns.expect(rest_project)
    @projects_ns.doc(security="Bearer")
    def put(self, project_id):
        current_user_id = get_jwt_identity()
        proj = Project.query.get(project_id)
        if not proj:
            return not_found("Project not found")
        if proj.owner_id != current_user_id:
            return {"message": "only owner may update project"}, 403

        payload = request.get_json() or {}
        try:
            validated = project_schema.load(payload, partial=True)
        except ValidationError as e:
            return e.messages, 400

        if "name" in validated:
            proj.name = validated["name"]
        if "description" in validated:
            proj.description = validated["description"]

        db.session.commit()
        return project_schema.dump(proj)

    @jwt_required()
    @projects_ns.doc(security="Bearer")
    def delete(self, project_id):
        current_user_id = get_jwt_identity()
        proj = Project.query.get(project_id)
        if not proj:
            return not_found("Project not found")
        if proj.owner_id != current_user_id:
            return {"message": "only owner may delete project"}, 403
        db.session.delete(proj)
        db.session.commit()
        return {"message": "deleted"}


# --------------------
# Tasks CRUD
# --------------------
@tasks_ns.route("/")
class TaskList(Resource):
    @jwt_required()
    @tasks_ns.expect(rest_task)
    @tasks_ns.doc(security="Bearer")
    def post(self):
        current_user_id = get_jwt_identity()
        payload = request.get_json() or {}
        try:
            validated = task_schema.load(payload)
        except ValidationError as e:
            return e.messages, 400

        # verify project exists
        project = Project.query.get(validated["project_id"])
        if not project:
            return not_found("Associated project not found")

        # only allow creating tasks if current user is project owner or assignee can be anyone (business rule)
        if project.owner_id != current_user_id:
            return {"message": "only project owner may create tasks"}, 403

        task = Task(
            title=validated["title"],
            description=validated.get("description"),
            status=validated.get("status", "pending"),
            due_date=validated.get("due_date"),
            project_id=validated["project_id"],
            assignee_id=validated.get("assignee_id")
        )
        db.session.add(task)
        db.session.commit()
        return task_schema.dump(task), 201

    def get(self):
        # Filtering params: project_id, assignee_id, status
        q = Task.query
        proj = request.args.get("project_id")
        assignee = request.args.get("assignee_id")
        status = request.args.get("status")
        if proj:
            q = q.filter_by(project_id=int(proj))
        if assignee:
            q = q.filter_by(assignee_id=int(assignee))
        if status:
            q = q.filter_by(status=status)
        tasks = q.all()
        return tasks_schema.dump(tasks)


@tasks_ns.route("/<int:task_id>")
class TaskItem(Resource):
    def get(self, task_id):
        t = Task.query.get(task_id)
        if not t:
            return not_found("Task not found")
        return task_schema.dump(t)

    @jwt_required()
    @tasks_ns.expect(rest_task)
    @tasks_ns.doc(security="Bearer")
    def put(self, task_id):
        current_user_id = get_jwt_identity()
        t = Task.query.get(task_id)
        if not t:
            return not_found("Task not found")

        # Only project owner or task assignee can update
        project = t.project
        if project.owner_id != current_user_id and (t.assignee_id != current_user_id):
            return {"message": "only project owner or assignee can update task"}, 403

        payload = request.get_json() or {}
        try:
            validated = task_schema.load(payload, partial=True)
        except ValidationError as e:
            return e.messages, 400

        for k, v in validated.items():
            if k == "due_date" and v is None:
                setattr(t, k, None)
            else:
                setattr(t, k, v)
        db.session.commit()
        return task_schema.dump(t)

    @jwt_required()
    @tasks_ns.doc(security="Bearer")
    def delete(self, task_id):
        current_user_id = get_jwt_identity()
        t = Task.query.get(task_id)
        if not t:
            return not_found("Task not found")
        project = t.project
        if project.owner_id != current_user_id:
            return {"message": "only project owner may delete task"}, 403
        db.session.delete(t)
        db.session.commit()
        return {"message": "deleted"}


# --------------------
# Simple health route & bootstrap
# --------------------
@app.route("/health")
def health():
    return {"status": "ok", "time": datetime.utcnow().isoformat()}


def create_app():
    return app


if __name__ == "__main__":
    # auto create DB file & tables if not exist
    with app.app_context():
        db.create_all()
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 5000)), debug=True)
