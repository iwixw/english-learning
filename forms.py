from flask_wtf import FlaskForm
from wtforms import (
    BooleanField,
    IntegerField,
    PasswordField,
    RadioField,
    SelectField,
    StringField,
    TextAreaField,
)
from wtforms.validators import DataRequired, Email, EqualTo, Length, NumberRange, Optional, ValidationError

from models import User


class LoginForm(FlaskForm):
    username = StringField(
        "Имя пользователя", validators=[DataRequired(message="Обязательное поле")]
    )
    password = PasswordField(
        "Пароль", validators=[DataRequired(message="Обязательное поле")]
    )
    remember = BooleanField("Запомнить меня")


class RegisterForm(FlaskForm):
    username = StringField(
        "Имя пользователя",
        validators=[
            DataRequired(message="Обязательное поле"),
            Length(min=3, max=80, message="От 3 до 80 символов"),
        ],
    )
    email = StringField(
        "Email",
        validators=[
            DataRequired(message="Обязательное поле"),
            Email(message="Некорректный email"),
        ],
    )
    password = PasswordField(
        "Пароль",
        validators=[
            DataRequired(message="Обязательное поле"),
            Length(min=6, message="Минимум 6 символов"),
        ],
    )
    password2 = PasswordField(
        "Повторите пароль",
        validators=[
            DataRequired(message="Обязательное поле"),
            EqualTo("password", message="Пароли не совпадают"),
        ],
    )
    role = SelectField(
        "Роль",
        choices=[("student", "Ученик"), ("teacher", "Преподаватель")],
        validators=[DataRequired()],
    )

    def validate_username(self, field):
        if User.query.filter_by(username=field.data).first():
            raise ValidationError("Это имя уже занято")

    def validate_email(self, field):
        if User.query.filter_by(email=field.data).first():
            raise ValidationError("Этот email уже зарегистрирован")


class TestForm(FlaskForm):
    title = StringField(
        "Название теста",
        validators=[
            DataRequired(message="Обязательное поле"),
            Length(max=200),
        ],
    )
    description = TextAreaField("Описание")
    difficulty = SelectField(
        "Сложность",
        choices=[
            ("easy", "Лёгкий"),
            ("medium", "Средний"),
            ("hard", "Сложный"),
        ],
    )
    category = SelectField(
        "Категория",
        choices=[
            ("grammar",    "Грамматика"),
            ("vocabulary", "Лексика"),
            ("reading",    "Чтение"),
            ("listening",  "Аудирование"),
            ("mixed",      "Смешанный"),
        ],
    )
    time_limit = IntegerField(
        "Лимит времени (минут, 0 = без ограничений)",
        validators=[Optional(), NumberRange(min=0, max=180)],
        default=0,
    )
    allow_retake = BooleanField("Разрешить повторное прохождение", default=True)


class AchievementForm(FlaskForm):
    name = StringField(
        "Название",
        validators=[DataRequired(message="Обязательное поле"), Length(max=100)],
    )
    description = StringField(
        "Описание",
        validators=[DataRequired(message="Обязательное поле"), Length(max=300)],
    )
    icon = SelectField(
        "Иконка",
        choices=[
            ("bi-award",         "🏆 Награда"),
            ("bi-star-fill",     "⭐ Звезда"),
            ("bi-trophy-fill",   "🏅 Кубок"),
            ("bi-patch-check",   "✅ Значок"),
            ("bi-lightning-fill","⚡ Молния"),
            ("bi-fire",          "🔥 Огонь"),
            ("bi-gem",           "💎 Алмаз"),
            ("bi-bookmark-fill", "🔖 Закладка"),
            ("bi-heart-fill",    "❤️ Сердце"),
            ("bi-rocket-fill",   "🚀 Ракета"),
        ],
    )
    color = SelectField(
        "Цвет",
        choices=[
            ("#7c3aed", "Фиолетовый"),
            ("#0ea5e9", "Синий"),
            ("#10b981", "Зелёный"),
            ("#f59e0b", "Жёлтый"),
            ("#f43f5e", "Красный"),
            ("#06b6d4", "Голубой"),
            ("#8b5cf6", "Лавандовый"),
        ],
    )
    condition_type = SelectField(
        "Условие",
        choices=[
            ("pass_test",      "Сдать конкретный тест (любой балл)"),
            ("score_test",     "Набрать X% и выше на конкретном тесте"),
            ("perfect_test",   "Получить 100% на конкретном тесте"),
            ("n_tests_author", "Сдать N тестов этого преподавателя"),
        ],
    )
    condition_value = IntegerField(
        "Значение (% или кол-во тестов)",
        validators=[Optional(), NumberRange(min=1, max=100)],
        default=80,
    )
    test_id = SelectField("Тест", coerce=int, validators=[Optional()])


class QuestionForm(FlaskForm):
    text = TextAreaField(
        "Вопрос", validators=[DataRequired(message="Обязательное поле")]
    )
    option_a = StringField(
        "Вариант A", validators=[DataRequired(message="Обязательное поле")]
    )
    option_b = StringField(
        "Вариант B", validators=[DataRequired(message="Обязательное поле")]
    )
    option_c = StringField(
        "Вариант C", validators=[DataRequired(message="Обязательное поле")]
    )
    option_d = StringField(
        "Вариант D", validators=[DataRequired(message="Обязательное поле")]
    )
    correct_answer = RadioField(
        "Правильный ответ",
        choices=[("a", "A"), ("b", "B"), ("c", "C"), ("d", "D")],
        validators=[DataRequired(message="Выберите правильный ответ")],
    )
