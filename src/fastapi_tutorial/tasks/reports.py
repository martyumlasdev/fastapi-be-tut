
from fastapi_tutorial.core.celery_app import celery_app
from fastapi_tutorial.db import SessionLocal
from fastapi_tutorial.models import Post
from fastapi_tutorial.tasks.email import send_email_task


@celery_app.task
def generate_post_report() -> dict[str, int]:
    with SessionLocal() as db:
        total_posts = db.query(Post).count()
        published_posts = (
            db.query(Post)
            .filter(Post.published.is_(True))
            .count()
        )

    report = {
        "total_posts": total_posts,
        "published_posts": published_posts,
    }

    subject = "Daily Post Report"
    body = (
        "<h2>Daily Post Report</h2>"
        f"<p>Total posts: {total_posts}</p>"
        f"<p>Published posts: {published_posts}</p>"
    )

    # Replace this with your own configured report recipient.
    recipient = "marty@example.com"

    send_email_task.apply_async(
        args=[recipient, subject, body],
        queue="emails",
    )

    print(f"Post report generated: {report}")
    return report
