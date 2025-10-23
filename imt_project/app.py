# app.py
import os
from flask import Flask, render_template, redirect, url_for, flash, request
from flask_migrate import Migrate
from flask_login import LoginManager, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash
from models import db, User, Playlist, BMIRecord
from forms import RegisterForm, LoginForm, BMICalcForm
from datetime import datetime

app = Flask(__name__)
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', '123123123')
app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv('DATABASE_URL', 'sqlite:///site.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)
migrate = Migrate(app, db)

with app.app_context():
    db.create_all()

login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message_category = 'info'


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


@app.route('/')
def home():
    if current_user.is_authenticated:
        return render_template('home_logged.html', username=current_user.username)
    return render_template('home.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    form = RegisterForm()
    if form.validate_on_submit():

        new_user = User(username=form.username.data,
                        email=form.email.data)
        new_user.set_password(form.password.data)
        db.session.add(new_user)
        try:
            db.session.commit()
            flash('Користувач зареєстрований успішно!', 'success')
            return redirect(url_for('login'))
        except Exception as e:
            db.session.rollback()
            flash('Помилка при створенні користувача. Можливо email/username вже зайняті.', 'danger')
    return render_template('register.html', form=form)


@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('profile'))
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data).first()
        if user and user.check_password(form.password.data):
            login_user(user)
            flash('Ви увійшли в систему.', 'success')
            next_page = request.args.get('next')
            return redirect(next_page) if next_page else redirect(url_for('profile'))
        else:
            flash('Невірний email або пароль.', 'danger')
    return render_template('login.html', form=form)


@app.route('/profile')
@login_required
def profile():
    return render_template('profile.html', playlists=current_user.playlists, email=current_user.email)


@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Ви вийшли зі свого аккаунта.', 'info')
    return redirect(url_for('home'))


@app.route('/bmi', methods=['GET', 'POST'])
@login_required
def bmi_calc():
    form = BMICalcForm()
    result = None
    category = None

    if form.validate_on_submit():
        weight = form.weight.data
        height_cm = form.height.data
        height_m = height_cm / 100
        bmi = round(weight / (height_m ** 2), 2)

        # зберігаємо результат у БД
        record = BMIRecord(weight=weight, height=height_cm, result=bmi, user_id=current_user.id)
        db.session.add(record)
        db.session.commit()

        result = bmi
        if bmi < 18.5:
            category = "Недостатня вага"
        elif bmi < 25:
            category = "Нормальна вага ✅"
        elif bmi < 30:
            category = "Надмірна вага ⚠️"
        else:
            category = "Ожиріння 🚨"

    return render_template('bmi_calc.html', form=form, result=result, category=category)


@app.route('/bmi-history')
@login_required
def bmi_history():
    records = BMIRecord.query.filter_by(user_id=current_user.id).order_by(BMIRecord.date.desc()).all()
    return render_template('bmi_history.html', records=records)


@app.route('/all_workouts')
@login_required
def all_workouts():
    latest_record = BMIRecord.query.filter_by(user_id=current_user.id).order_by(BMIRecord.date.desc()).first()
    suggested_playlist = None
    other_playlists = []

    if latest_record:
        bmi = latest_record.result

        if bmi < 18.5:

            suggested_playlist = 'https://www.youtube.com/watch?v=iAMk8yp4kfw'
            other_playlists = [
                {
                    'title': 'Силові вдома без залу',
                    'url': 'https://www.youtube.com/watch?v=zXLwlRGfCMQ'
                },
                {
                    'title': 'Кардіо для витривалості',
                    'url': 'https://www.youtube.com/watch?v=dRQf3yFXO1Y'
                },
                {
                    'title': '',
                    'url': 'https://www.youtube.com/watch?v=ml6cT4AZdqI'
                }
            ]

        elif 18.5 <= bmi < 30:

            suggested_playlist = 'https://www.youtube.com/watch?v=bdCX8Nb_2Mg   '
            other_playlists = [
                {
                    'title': 'Розтяжка та мобільність',
                    'url': 'https://www.youtube.com/watch?v=dRQf3yFXO1Y'
                },
                {
                    'title': 'Кардіо для підтримки форми',
                    'url': 'https://www.youtube.com/watch?v=zXLwlRGfCMQ'
                },
                {
                    'title': '',
                    'url': 'https://www.youtube.com/watch?v=ml6cT4AZdqI'
                }
            ]

        else:

            suggested_playlist = 'https://www.youtube.com/watch?v=bdCX8Nb_2Mg'
            other_playlists = [
                {
                    'title': 'Легке кардіо для початківців',
                    'url': 'https://www.youtube.com/watch?v=dRQf3yFXO1Y'
                },
                {
                    'title': 'Розтяжка після тренувань',
                    'url': 'https://www.youtube.com/watch?v=qDYtcnKiALQ&list=PLh13OF-FPwGEUkv48rBhGojXSHUa9_X_e'
                },
                {
                    'title': '',
                    'url': 'https://www.youtube.com/watch?v=ml6cT4AZdqI'
                }
            ]

    return render_template(
        'all_workouts.html',
        suggested_playlist=suggested_playlist,
        other_playlists=other_playlists
    )


@app.route('/tips')
@login_required
def tips():
    latest_record = BMIRecord.query.filter_by(user_id=current_user.id).order_by(BMIRecord.date.desc()).first()

    if not latest_record:
        return render_template('tips.html', message="Спочатку розрахуйте ваш ІМТ.")

    bmi = latest_record.result

    if bmi < 18.5:
        category = 'Недостатня вага'
        advice = 'Сконцентруйся на силових тренуваннях для нарощення м’язів та споживай більше калорій.'
        playlist = 'https://www.youtube.com/watch?v=ml6cT4AZdqI&list=PLrSe9zogtL4bqrmU98Ko8z5cMPQnL6BFf'
    elif 18.5 <= bmi < 25:
        category = 'Нормальна вага'
        advice = 'Підтримуй баланс між кардіо та силовими тренуваннями.'
        playlist = 'https://www.youtube.com/watch?v=UoC_O3HzsH0&list=PL7Y4O4eYcClt1cS5nIuv7jSmh6XYaXphL'
    elif 25 <= bmi < 30:
        category = 'Надмірна вага'
        advice = 'Фокус на кардіо + легке силове навантаження.'
        playlist = 'https://www.youtube.com/watch?v=XAI3rU2zWwI'
    else:
        category = 'Ожиріння'
        advice = 'Почни з простих вправ і поступово збільшуй навантаження.'
        playlist = 'https://www.youtube.com/watch?v=UoC_O3HzsH0&list=PL7Y4O4eYcClt1cS5nIuv7jSmh6XYaXphL'

    return render_template('tips.html', bmi=bmi, category=category, advice=advice, playlist=playlist)


@app.route('/save_playlist', methods=['POST'])
@login_required
def save_playlist():
    playlist_link = request.form.get('playlist')

    if not playlist_link:
        flash("Посилання на плейліст не знайдено.", "error")
        return redirect(request.referrer)


    new_playlist = Playlist(link=playlist_link, user_id=current_user.id)
    db.session.add(new_playlist)
    db.session.commit()

    flash("Плейліст збережено у вашому профілі!", "success")
    return redirect(url_for('profile'))


@app.route("/delete_playlist/<int:playlist_id>", methods=["POST"])
@login_required
def delete_playlist(playlist_id):
    playlist = Playlist.query.get_or_404(playlist_id)
    if playlist.user_id != current_user.id:
        flash("⛔ Це не ваш плейліст!", "danger")
        return redirect(url_for("profile"))

    db.session.delete(playlist)
    db.session.commit()
    flash("🗑️ Плейліст видалено!", "success")
    return redirect(url_for("profile"))


@app.route('/politics')
def politics():
    return render_template('politics.html')


@app.route("/subscription-info")
def subscription_info():
    return render_template("subscription_info.html")


if __name__ == '__main__':
    app.run(debug=True)
