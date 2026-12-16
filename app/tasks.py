import time
import json

from flask import current_app, render_template
from rq import get_current_job

from app import create_app, db
from app.models import User, Post, Task
from app.email import send_email


def example(seconds):
    print('Starting task')

    for i in range(seconds):
        print(f'Progress: {i + 1}/{seconds}')
        time.sleep(1)

    print('Task completed')

    return 'Success'


def _set_task_progress(progress):
    job = get_current_job()

    if job is None:
        return

    job.meta['progress'] = progress
    job.save_meta()

    task = db.session.get(Task, job.id)

    if task is None:
        return

    task.user.add_notification(
        'task_progress',
        {
            'task_id': job.id,
            'progress': progress
        }
    )

    if progress >= 100:
        task.complete = True

    db.session.commit()


def export_posts(user_id):
    app = create_app()

    with app.app_context():
        try:
            _set_task_progress(0)

            user = db.session.get(User, user_id)

            if user is None:
                raise ValueError('User not found')

            posts = db.session.scalars(
                user.posts.select().order_by(
                    Post.timestamp.asc()
                )
            ).all()

            total_posts = len(posts)
            data = []

            for i, post in enumerate(posts, start=1):
                data.append({
                    'body': post.body,
                    'timestamp': post.timestamp.isoformat()
                })

                _set_task_progress(
                    90 * i // total_posts
                )

            send_email(
                '[Microblog] Your blog posts',
                sender=app.config['ADMINS'][0],
                recipients=[user.email],
                text_body=render_template(
                    'email/export_posts.txt',
                    user=user
                ),
                html_body=render_template(
                    'email/export_posts.html',
                    user=user
                ),
                attachments=[
                    (
                        'posts.json',
                        'application/json',
                        json.dumps(
                            {'posts': data},
                            indent=4,
                            ensure_ascii=False
                        ).encode('utf-8')
                    )
                ],
                sync=True
            )

            _set_task_progress(100)

        except Exception:
            db.session.rollback()

            current_app.logger.exception(
                'Post export failed'
            )

            job = get_current_job()

            if job is not None:
                task = db.session.get(Task, job.id)

                if task is not None:
                    task.complete = True

                    task.user.add_notification(
                        'task_failed',
                        {'task_id': task.id}
                    )

                    db.session.commit()

            raise