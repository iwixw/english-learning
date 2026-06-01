from datetime import datetime, timezone

from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(20), nullable=False)  # 'student' or 'teacher'
    created_at = db.Column(db.DateTime, default=lambda: datetime.now())

    # Teacher relationships
    tests_created = db.relationship(
        "Test", backref="author", lazy="dynamic", cascade="all, delete-orphan"
    )

    # Student relationships
    test_results = db.relationship(
        "TestResult", backref="student", lazy="dynamic", cascade="all, delete-orphan"
    )

    def set_password(self, password):
        self.password_hash = generate_password_hash(password, method="pbkdf2:sha256")

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Test(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, default="")
    difficulty = db.Column(db.String(20), default="medium")  # easy, medium, hard
    teacher_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    is_published = db.Column(db.Boolean, default=False)
    category = db.Column(db.String(50), default="mixed")
    time_limit = db.Column(db.Integer, nullable=True)  # minutes, None = no limit
    passage = db.Column(db.Text, nullable=True)          # reading: text passage
    audio_filename = db.Column(db.String(200), nullable=True)  # listening: original name / "has audio" flag
    audio_data = db.Column(db.LargeBinary, nullable=True)       # listening: file bytes (persisted in DB)
    audio_mimetype = db.Column(db.String(60), nullable=True)    # listening: content type for serving
    allow_retake = db.Column(db.Boolean, default=True)   # can student retake this test
    created_at = db.Column(db.DateTime, default=lambda: datetime.now())

    questions = db.relationship(
        "Question", backref="test", lazy="dynamic", cascade="all, delete-orphan"
    )
    results = db.relationship(
        "TestResult", backref="test", lazy="dynamic", cascade="all, delete-orphan"
    )
    ratings = db.relationship(
        "TestRating", backref="test", lazy="dynamic", cascade="all, delete-orphan"
    )
    comments = db.relationship(
        "TestComment", backref="test", lazy="dynamic", cascade="all, delete-orphan"
    )


class Question(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    test_id = db.Column(db.Integer, db.ForeignKey("test.id"), nullable=False)
    text = db.Column(db.Text, nullable=False)
    option_a = db.Column(db.String(300), nullable=False)
    option_b = db.Column(db.String(300), nullable=False)
    option_c = db.Column(db.String(300), nullable=False)
    option_d = db.Column(db.String(300), nullable=False)
    correct_answer = db.Column(db.String(1), nullable=False)  # 'a', 'b', 'c', 'd'
    order = db.Column(db.Integer, default=0)


class TestResult(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    test_id = db.Column(db.Integer, db.ForeignKey("test.id"), nullable=False)
    score = db.Column(db.Integer, nullable=False)
    total = db.Column(db.Integer, nullable=False)
    percentage = db.Column(db.Float, nullable=False)
    completed_at = db.Column(db.DateTime, default=lambda: datetime.now())

    answers = db.relationship(
        "StudentAnswer", backref="result", lazy="dynamic", cascade="all, delete-orphan"
    )


class Achievement(db.Model):
    id          = db.Column(db.Integer, primary_key=True)
    teacher_id  = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    name        = db.Column(db.String(100), nullable=False)
    description = db.Column(db.String(300), nullable=False)
    icon        = db.Column(db.String(50),  default="bi-award")
    color       = db.Column(db.String(20),  default="#7c3aed")
    # condition_type:
    #   pass_test      — сдал конкретный тест (любой балл)
    #   score_test     — набрал >= X% на конкретном тесте
    #   perfect_test   — 100% на конкретном тесте
    #   n_tests_author — сдал N тестов этого преподавателя
    condition_type  = db.Column(db.String(50),  nullable=False)
    condition_value = db.Column(db.Integer,     nullable=True)   # порог % или кол-во тестов
    test_id         = db.Column(db.Integer, db.ForeignKey("test.id"), nullable=True)
    created_at      = db.Column(db.DateTime, default=lambda: datetime.now())

    teacher = db.relationship("User",  foreign_keys=[teacher_id])
    test    = db.relationship("Test",  foreign_keys=[test_id])


class TestRating(db.Model):
    id         = db.Column(db.Integer, primary_key=True)
    test_id    = db.Column(db.Integer, db.ForeignKey("test.id"), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    rating     = db.Column(db.Integer, nullable=False)  # 1–5
    created_at = db.Column(db.DateTime, default=lambda: datetime.now())
    student    = db.relationship("User", foreign_keys=[student_id])


class TestComment(db.Model):
    id         = db.Column(db.Integer, primary_key=True)
    test_id    = db.Column(db.Integer, db.ForeignKey("test.id"), nullable=False)
    user_id    = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    text       = db.Column(db.Text, nullable=False)
    parent_id  = db.Column(db.Integer, db.ForeignKey("test_comment.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now())
    user    = db.relationship("User", foreign_keys=[user_id])
    replies = db.relationship("TestComment",
                              backref=db.backref("parent", remote_side="TestComment.id"),
                              lazy="dynamic", cascade="all, delete-orphan")


class Lesson(db.Model):
    id          = db.Column(db.Integer, primary_key=True)
    teacher_id  = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    title       = db.Column(db.String(200), nullable=False)
    description = db.Column(db.String(400), default="")
    level       = db.Column(db.String(10), default="A1")   # A1 A2 B1 B2 C1
    category    = db.Column(db.String(50), default="grammar")
    content     = db.Column(db.Text, default="")           # main lesson text (markdown-like)
    is_published = db.Column(db.Boolean, default=False)
    created_at  = db.Column(db.DateTime, default=lambda: datetime.now())

    teacher = db.relationship("User", foreign_keys=[teacher_id])


class StudentAnswer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    result_id = db.Column(db.Integer, db.ForeignKey("test_result.id"), nullable=False)
    question_id = db.Column(db.Integer, db.ForeignKey("question.id"), nullable=False)
    selected_answer = db.Column(db.String(1), nullable=False)
    is_correct = db.Column(db.Boolean, nullable=False)

    question = db.relationship("Question")
