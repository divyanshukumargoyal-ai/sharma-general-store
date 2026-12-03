
from flask import Flask, render_template, request, redirect, session, jsonify
from werkzeug.utils import secure_filename
from functools import wraps
import os
import psycopg2

app = Flask(__name__)
app.config["UPLOAD_FOLDER"] = "static/uploads"
os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
app.secret_key = os.environ.get("SECRET_KEY", "local-development-key-change-before-deploy")


class CursorAdapter:
    def __init__(self, cursor):
        self.cursor = cursor

    def execute(self, query, params=None):
        query = query.replace("?", "%s")
        self.cursor.execute(query, params or ())
        return self

    def fetchone(self):
        return self.cursor.fetchone()

    def fetchall(self):
        return self.cursor.fetchall()


class ConnectionAdapter:
    def __init__(self, connection):
        self.connection = connection

    def cursor(self):
        return CursorAdapter(self.connection.cursor())

    def commit(self):
        self.connection.commit()

    def rollback(self):
        self.connection.rollback()

    def close(self):
        self.connection.close()


def connect_db():
    database_url = os.environ.get("DATABASE_URL")

    if not database_url:
        raise RuntimeError("DATABASE_URL environment variable missing")

    connection = psycopg2.connect(
        database_url,
        sslmode="require"
    )

    return ConnectionAdapter(connection)


# Admin Login Details
ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD")


def admin_required(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        if not session.get("admin_logged_in"):
            return redirect("/admin_login")
        return func(*args, **kwargs)
    return wrapper


@app.route("/admin_login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")

        if (ADMIN_USERNAME and ADMIN_PASSWORD
                and username == ADMIN_USERNAME
                and password == ADMIN_PASSWORD):
            session["admin_logged_in"] = True
            return redirect("/add_product")

        return render_template(
            "admin_login.html",
            error="गलत Username या Password"
        )

    return render_template("admin_login.html")



@app.route("/admin_logout")
def admin_logout():
    session.pop("admin_logged_in", None)
    return redirect("/admin_login")




def create_table():
    con = connect_db()
    cur = con.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id SERIAL PRIMARY KEY,
            customer TEXT,
            product TEXT,
            quantity INTEGER
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS products (
            id SERIAL PRIMARY KEY,
            name TEXT,
            price DOUBLE PRECISION,
            quantity INTEGER,
            image TEXT
        )
    """)

    cur.execute("""
        ALTER TABLE products
        ADD COLUMN IF NOT EXISTS image TEXT
    """)

    con.commit()
    con.close()
    



@app.route("/")
def home():
    con = connect_db()
    cur = con.cursor()

    cur.execute("SELECT * FROM products ORDER BY name")
    products = cur.fetchall()

    con.close()

    return render_template("index.html", products=products)

@app.route("/order", methods=["POST"])
def order():
    customer = request.form["customer"]
    product = request.form["product"]
    quantity = int(request.form["quantity"])

    con = connect_db()
    cur = con.cursor()

    cur.execute(
        "INSERT INTO orders (customer, product, quantity) VALUES (?, ?, ?)",
        (customer, product, quantity)
    )

    con.commit()
    con.close()

    return redirect("/orders")



@app.route("/orders")
@admin_required
def show_orders():
    con = connect_db()
    cur = con.cursor()

    cur.execute("SELECT * FROM orders ORDER BY id DESC")
    orders = cur.fetchall()

    cur.execute("SELECT COALESCE(MAX(id), 0) FROM orders")
    latest_order_id = cur.fetchone()[0]

    con.close()

    return render_template(
        "orders.html",
        orders=orders,
        latest_order_id=latest_order_id
    )


@app.route("/new_orders")
@admin_required
def new_orders():
    after_id = request.args.get("after", 0, type=int)

    con = connect_db()
    cur = con.cursor()

    cur.execute("""
        SELECT id, customer, product, quantity
        FROM orders
        WHERE id > ?
        ORDER BY id ASC
    """, (after_id,))

    orders = cur.fetchall()
    con.close()

    return jsonify({
        "orders": [
            {
                "id": o[0],
                "customer": o[1],
                "product": o[2],
                "quantity": o[3]
            }
            for o in orders
        ]
    })


# Add Product Page

# Add Product Page

@app.route("/add_product", methods=["GET", "POST"])
@admin_required
def add_product():

    if request.method == "POST":
        name = request.form["name"]
        price = float(request.form["price"])
        quantity = int(request.form["quantity"])

        image = request.files.get("image")
        filename = ""

        if image and image.filename:
            filename = secure_filename(image.filename)
            image.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))

        con = connect_db()
        cur = con.cursor()

        cur.execute(
            "INSERT INTO products (name, price, quantity, image) VALUES (?, ?, ?, ?)",
            (name, price, quantity, filename)
        )

        con.commit()
        con.close()

        return redirect("/products")

    return render_template("add_product.html")




# Show and Search Products
@app.route("/products")
def show_products():

    
    search = request.args.get("search", "")

    con = connect_db()
    cur = con.cursor()

    cur.execute(
        "SELECT * FROM products WHERE name LIKE ?",
        ('%' + search + '%',)
    )

    products = cur.fetchall()

    con.close()

    return render_template(
        "products.html",
        products=products,
        search=search
    )



# Edit Product
@app.route("/edit_product/<int:id>", methods=["GET", "POST"])
@admin_required
def edit_product(id):

    con = connect_db()
    cur = con.cursor()

    if request.method == "POST":

        name = request.form["name"]
        price = float(request.form["price"])
        quantity = int(request.form["quantity"])

        cur.execute("""
            UPDATE products
            SET name=?, price=?, quantity=?
            WHERE id=?
        """, (name, price, quantity, id))

        con.commit()
        con.close()

        return redirect("/products")

    cur.execute("SELECT * FROM products WHERE id=?", (id,))
    product = cur.fetchone()

    con.close()

    if product is None:
        return "Product Not Found", 404

    return render_template("edit_product.html", product=product)



# Delete Product
@app.route("/delete_product/<int:id>", methods=["POST"])
@admin_required
def delete_product(id):

    con = connect_db()
    cur = con.cursor()

    cur.execute("DELETE FROM products WHERE id=?", (id,))

    con.commit()
    con.close()

    return redirect("/products")

@app.route("/add_to_cart/<int:id>", methods=["POST"])
def add_to_cart(id):

    con = connect_db()
    cur = con.cursor()

    cur.execute("SELECT id FROM products WHERE id=?", (id,))
    product = cur.fetchone()

    con.close()

    if product is None:
        return "Product Not Found", 404

    cart = session.get("cart", {})

    key = str(id)
    cart[key] = cart.get(key, 0) + 1

    session["cart"] = cart

    return redirect("/products")
@app.route("/cart")
def view_cart():

    cart = session.get("cart", {})
    cart_items = []
    grand_total = 0

    con = connect_db()
    cur = con.cursor()

    for product_id, quantity in cart.items():

        cur.execute(
            "SELECT * FROM products WHERE id=?",
            (int(product_id),)
        )

        product = cur.fetchone()

        if product:
            total = product[2] * quantity
            grand_total += total

            cart_items.append({
                "id": product[0],
                "name": product[1],
                "price": product[2],
                "quantity": quantity,
                "total": total
            })

    con.close()

    return render_template(
        "cart.html",
        cart_items=cart_items,
        grand_total=grand_total
    ) 
@app.route("/remove_from_cart/<int:id>", methods=["POST"])
def remove_from_cart(id):

    cart = session.get("cart", {})

    cart.pop(str(id), None)

    session["cart"] = cart

    return redirect("/cart")
@app.route("/update_cart/<int:id>/<action>", methods=["POST"])
def update_cart(id, action):

    cart = session.get("cart", {})
    key = str(id)

    if key in cart:

        if action == "increase":
            cart[key] += 1

        elif action == "decrease":
            cart[key] -= 1

            if cart[key] <= 0:
                cart.pop(key)

    session["cart"] = cart

    return redirect("/cart")
@app.route("/checkout", methods=["GET", "POST"])
def checkout():

    cart = session.get("cart", {})

    if not cart:
        return redirect("/cart")

    if request.method == "POST":

        customer = request.form["customer"].strip()

        if not customer:
            return "Customer name is required", 400

        con = connect_db()
        cur = con.cursor()

        try:
            items = []

            # First check all products and their stock
            for product_id, quantity in cart.items():

                cur.execute(
                    "SELECT id, name, quantity FROM products WHERE id=?",
                    (int(product_id),)
                )

                product = cur.fetchone()

                if product is None:
                    raise ValueError("Product not found!")

                if product[2] < quantity:
                    raise ValueError(
                        f"Insufficient stock for {product[1]}. Available: {product[2]}"
                    )

                items.append((product[0], product[1], quantity))

            # Save orders and reduce stock
            for product_id, name, quantity in items:

                cur.execute(
                    "INSERT INTO orders (customer, product, quantity) VALUES (?, ?, ?)",
                    (customer, name, quantity)
                )

                cur.execute(
                    "UPDATE products SET quantity = quantity - ? WHERE id=?",
                    (quantity, product_id)
                )

            con.commit()

        except (ValueError, psycopg2.Error) as e:
            con.rollback()
            con.close()
            return str(e), 400

        con.close()
        session.pop("cart", None)

        return redirect("/")

    return render_template("checkout.html")


# Edit order page
@app.route("/edit/<int:id>")
@admin_required
def edit_order(id):
    con = connect_db()
    cur = con.cursor()

    cur.execute("SELECT * FROM orders WHERE id=?", (id,))
    order = cur.fetchone()

    con.close()

    if order is None:
        return "Order not found", 404

    return render_template("edit.html", order=order)


# Update order
@app.route("/update/<int:id>", methods=["POST"])
@admin_required
def update_order(id):
    customer = request.form["customer"]
    product = request.form["product"]
    quantity = int(request.form["quantity"])

    con = connect_db()
    cur = con.cursor()

    cur.execute("""
        UPDATE orders
        SET customer=?, product=?, quantity=?
        WHERE id=?
    """, (customer, product, quantity, id))

    con.commit()
    con.close()

    return redirect("/orders")


# Delete order
@app.route("/delete/<int:id>", methods=["POST"])
@admin_required
def delete_order(id):
    con = connect_db()
    cur = con.cursor()

    cur.execute("DELETE FROM orders WHERE id=?", (id,))

    con.commit()
    con.close()

    return redirect("/orders")


create_table()

if __name__ == "__main__":
    app.run(debug=True)



