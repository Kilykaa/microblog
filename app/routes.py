from datetime import datetime, timezone

from langdetect import detect, LangDetectException

import sqlalchemy as sa

from flask_babel import gettext as _

from flask import jsonify

from app.translate import translate

from flask import (
    render_template,
    flash,
    redirect,
    url_for,
    request
)

from flask_login import (
    current_user,
    login_user,
    logout_user,
    login_required
)

from app import app, db

from app.forms import (
    LoginForm,
    RegistrationForm,
    EditProfileForm,
    EmptyForm,
    PostForm,
    ResetPasswordRequestForm,
    ResetPasswordForm
)

from app.models import User, Post
from app.email import send_password_reset_email

# Остання активність користувача
@app.before_request
def before_request():
    if current_user.is_authenticated:
        current_user.last_seen = datetime.now(timezone.utc)
        db.session.commit()


# Головна сторінка
@app.route('/', methods=['GET', 'POST'])
@app.route('/index', methods=['GET', 'POST'])
@login_required
def index():
    form = PostForm()

    if form.validate_on_submit():
        try:
            language = detect(form.post.data)
        except LangDetectException:
            language = ''

        post = Post(
            body=form.post.data,
            author=current_user,
            language=language
        )

        db.session.add(post)
        db.session.commit()

        flash(_('Your post is now live!'))

        return redirect(url_for('index'))

    page = request.args.get('page', 1, type=int)

    posts = db.paginate(
        current_user.following_posts(),
        page=page,
        per_page=app.config['POSTS_PER_PAGE'],
        error_out=False
    )

    next_url = url_for('index', page=posts.next_num) \
        if posts.has_next else None

    prev_url = url_for('index', page=posts.prev_num) \
        if posts.has_prev else None

    return render_template(
        'index.html',
        title=_('Home'),
        form=form,
        posts=posts.items,
        next_url=next_url,
        prev_url=prev_url
    )

# Загальна стрічка публікацій
@app.route('/explore')
@login_required
def explore():
    page = request.args.get('page', 1, type=int)

    query = sa.select(Post).order_by(
        Post.timestamp.desc()
    )

    posts = db.paginate(
        query,
        page=page,
        per_page=app.config['POSTS_PER_PAGE'],
        error_out=False
    )

    next_url = url_for('explore', page=posts.next_num) \
        if posts.has_next else None

    prev_url = url_for('explore', page=posts.prev_num) \
        if posts.has_prev else None

    return render_template(
        'index.html',
        title='Explore',
        posts=posts.items,
        next_url=next_url,
        prev_url=prev_url
    )


# Авторизація
@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('index'))

    form = LoginForm()

    if form.validate_on_submit():
        user = db.session.scalar(
            sa.select(User).where(
                User.username == form.username.data
            )
        )

        if user is None or not user.check_password(
            form.password.data
        ):
            flash(_('Invalid username or password'))

            return redirect(url_for('login'))

        login_user(
            user,
            remember=form.remember_me.data
        )

        return redirect(url_for('index'))

    return render_template(
        'login.html',
        title='Sign In',
        form=form
    )


# Вихід з акаунта
@app.route('/logout')
def logout():
    logout_user()

    return redirect(url_for('index'))


# Реєстрація
@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('index'))

    form = RegistrationForm()

    if form.validate_on_submit():
        user = User(
            username=form.username.data,
            email=form.email.data
        )

        user.set_password(form.password.data)

        db.session.add(user)
        db.session.commit()

        flash(_('Registration successful!'))

        return redirect(url_for('login'))

    return render_template(
        'register.html',
        title='Register',
        form=form
    )


# Профіль користувача
@app.route('/user/<username>')
@login_required
def user(username):
    user = db.first_or_404(
        sa.select(User).where(
            User.username == username
        )
    )

    page = request.args.get('page', 1, type=int)

    query = user.posts.select().order_by(
        Post.timestamp.desc()
    )

    posts = db.paginate(
        query,
        page=page,
        per_page=app.config['POSTS_PER_PAGE'],
        error_out=False
    )

    next_url = url_for(
        'user',
        username=username,
        page=posts.next_num
    ) if posts.has_next else None

    prev_url = url_for(
        'user',
        username=username,
        page=posts.prev_num
    ) if posts.has_prev else None

    form = EmptyForm()

    return render_template(
        'user.html',
        user=user,
        posts=posts.items,
        form=form,
        next_url=next_url,
        prev_url=prev_url
    )


# Редагування профілю
@app.route('/edit_profile', methods=['GET', 'POST'])
@login_required
def edit_profile():
    form = EditProfileForm(current_user.username)

    if form.validate_on_submit():
        current_user.username = form.username.data
        current_user.about_me = form.about_me.data

        db.session.commit()

        flash(_('Your changes have been saved.'))

        return redirect(
            url_for(
                'user',
                username=current_user.username
            )
        )

    elif request.method == 'GET':
        form.username.data = current_user.username
        form.about_me.data = current_user.about_me

    return render_template(
        'edit_profile.html',
        title='Edit Profile',
        form=form
    )


# Підписка на користувача
@app.route('/follow/<username>', methods=['POST'])
@login_required
def follow(username):
    form = EmptyForm()

    if not form.validate_on_submit():
        return redirect(url_for('index'))

    user = db.first_or_404(
        sa.select(User).where(
            User.username == username
        )
    )

    if user == current_user:
        flash(_('You cannot follow yourself!'))

    else:
        current_user.follow(user)
        db.session.commit()

        flash(_('You are following %(username)s!', username=username))

    return redirect(
        url_for('user', username=username)
    )


# Відписка від користувача
@app.route('/unfollow/<username>', methods=['POST'])
@login_required
def unfollow(username):
    form = EmptyForm()

    if not form.validate_on_submit():
        return redirect(url_for('index'))

    user = db.first_or_404(
        sa.select(User).where(
            User.username == username
        )
    )

    if user == current_user:
        flash(_('You cannot unfollow yourself!'))

    else:
        current_user.unfollow(user)
        db.session.commit()

        flash(_('You unfollowed %(username)s.', username=username))

    return redirect(
        url_for('user', username=username)
    )
@app.route('/reset_password_request', methods=['GET', 'POST'])
def reset_password_request():
    if current_user.is_authenticated:
        return redirect(url_for('index'))

    form = ResetPasswordRequestForm()

    if form.validate_on_submit():
        user = db.session.scalar(
            sa.select(User).where(
                User.email == form.email.data
            )
        )

        if user:
            send_password_reset_email(user)

        flash(_('Check your email for the instructions to reset your password'))

        return redirect(url_for('login'))

    return render_template(
        'reset_password_request.html',
        title='Reset Password',
        form=form
    )
@app.route('/reset_password/<token>', methods=['GET', 'POST'])
def reset_password(token):
    if current_user.is_authenticated:
        return redirect(url_for('index'))

    user = User.verify_reset_password_token(token)

    if not user:
        return redirect(url_for('index'))

    form = ResetPasswordForm()

    if form.validate_on_submit():
        user.set_password(form.password.data)

        db.session.commit()

        flash(_('Your password has been reset.'))

        return redirect(url_for('login'))

    return render_template(
        'reset_password.html',
        form=form
    )
@app.route('/translate', methods=['POST'])
@login_required
def translate_text():
    data = request.get_json(silent=True)

    if not data or not all(
        field in data for field in
        ('text', 'source_language', 'dest_language')
    ):
        return jsonify({'error': 'Invalid request'}), 400

    return jsonify({
        'text': translate(
            data['text'],
            data['source_language'],
            data['dest_language']
        )
    })