FROM python:3.14-slim

ENV PYTHONUNBUFFERED=1

WORKDIR /home/microblog

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt
RUN pip install --no-cache-dir gunicorn "pymysql[rsa]"

COPY app app
COPY migrations migrations
COPY microblog.py config.py babel.cfg ./
COPY boot.sh .

RUN chmod +x boot.sh
RUN useradd --no-create-home --home-dir /home/microblog microblog \
    && chown -R microblog:microblog /home/microblog

USER microblog

EXPOSE 5000

ENTRYPOINT ["./boot.sh"]