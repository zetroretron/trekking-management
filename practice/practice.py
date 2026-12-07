from flask import Flask

app = Flask(__name__)

@app.route("/")
def home():
    return "Hello World"

@app.route("/student")
def student():
    return {
        "name": "Rahul",
        "marks": 85,
        "passed": True
    }
books = [
    {"id": 1, "name": "Python"},
    {"id": 2, "name": "Java"},
    {"id": 3, "name": "Mathematics"}
]


@app.route("/books/<int:book_id>")
def get_book(book_id):
    for book in books:
        if book["id"] == book_id:
            return book

    return {"error": "Book not found"}, 404
    
from flask import request

@app.route("/books", methods=["POST"])
def add_book():
    data = request.get_json()
    books.append(data)

    return {"message": "Book added"}, 201

if __name__ == "__main__":
    app.run(debug=True)

