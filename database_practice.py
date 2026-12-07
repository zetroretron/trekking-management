from flask import Flask
from flask_sqlalchemy import SQLAlchemy

app = Flask(__name__)

app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///library.db"

db = SQLAlchemy(app)

class Book(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)

with app.app_context():
    db.create_all()

    books = Book.query.all()
    book = db.session.get(Book, 1)

    if book:
        book.name = "Advanced Python"
        db.session.commit()
    for book in books:
        print(book.id, book.name)


    # book = Book(name="Python")
    # db.session.add(book)
    # db.session.commit()
