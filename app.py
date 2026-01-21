from flask import Flask, render_template, request, session, redirect, url_for, flash
from flask_mysqldb import MySQL
from datetime import datetime
import MySQLdb.cursors

app = Flask(__name__)
app.secret_key = 'tanjona_gest_stock_2026'

# --- Configuration de la base de données (Aiven) ---
app.config['MYSQL_HOST'] = 'stock-trakoto05-0512.h.aivencloud.com'
app.config['MYSQL_PORT'] = 12516
app.config['MYSQL_USER'] = 'avnadmin'
app.config['MYSQL_PASSWORD'] = 'AVNS_JPBy7mftna1JCMSIcwg'
app.config['MYSQL_DB'] = 'defaultdb'

mysql = MySQL(app)

# --- Initialisation de la Base de Données ---
def init_db(app):
    with app.app_context():
        db = MySQLdb.connect(
            host=app.config['MYSQL_HOST'],
            port=app.config['MYSQL_PORT'],
            user=app.config['MYSQL_USER'],
            passwd=app.config['MYSQL_PASSWORD']
        )
        cursor = db.cursor()
        db_name = app.config['MYSQL_DB']
        cursor.execute(f"CREATE DATABASE IF NOT EXISTS {db_name}")
        cursor.execute(f"USE {db_name}")

        # 1. Table Utilisateurs
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id_users INT AUTO_INCREMENT PRIMARY KEY,
                username VARCHAR(50) UNIQUE NOT NULL,
                password VARCHAR(255) NOT NULL,
                role ENUM('Administrateur', 'Magasinier entree', 'Magasinier sortie') NOT NULL
            )
        """)

        # 2. Table Produits (Spécial Télécom)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id_products INT AUTO_INCREMENT PRIMARY KEY,
                name_products VARCHAR(100) NOT NULL,
                serie_products VARCHAR(100),
                ref_products VARCHAR(50) UNIQUE,
                marque_products VARCHAR(50),
                family_products VARCHAR(50),
                quantity_products INT DEFAULT 0,
                price_enter DECIMAL(10,2),
                price_exit DECIMAL(10,2),
                emplacement VARCHAR(50),
                description TEXT
            )
        """)

        # 3. Table Mouvements (Corrigée pour accepter NULL)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS mouvements (
                id_mouvements INT AUTO_INCREMENT PRIMARY KEY,
                products_info INT,
                type_mouvements ENUM('entree', 'sortie') NOT NULL,
                status_mouvements ENUM('en attente', 'approuve') DEFAULT 'en attente',
                quantity INT NOT NULL,
                date_mouvements TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                user_source INT,
                user_validate INT NULL,
                FOREIGN KEY (products_info) REFERENCES products(id_products),
                FOREIGN KEY (user_source) REFERENCES users(id_users),
                FOREIGN KEY (user_validate) REFERENCES users(id_users)
            )
        """)

        # 4. Vue pour l'affichage (Utilise LEFT JOIN pour voir les demandes en attente)
        cursor.execute("DROP VIEW IF EXISTS vue_mouv")
        cursor.execute("""
            CREATE VIEW vue_mouv AS 
            SELECT 
                m.id_mouvements, m.type_mouvements, m.status_mouvements, m.quantity, m.date_mouvements,
                p.name_products, p.marque_products, p.ref_products, p.id_products,
                u1.username as username_source, 
                u2.username as username_validate 
            FROM mouvements m
            JOIN products p ON m.products_info = p.id_products
            LEFT JOIN users u1 ON m.user_source = u1.id_users
            LEFT JOIN users u2 ON m.user_validate = u2.id_users
        """)

        # 5. Admin par défaut
        cursor.execute("SELECT COUNT(*) FROM users")
        if cursor.fetchone()[0] == 0:
            cursor.execute("INSERT INTO users (username, password, role) VALUES ('admin', 'admin', 'Administrateur')")
        
        db.commit()
        cursor.close()
        db.close()
        print("✅ Système prêt : Base de données synchronisée.")

# --- Filtres Jinja ---
@app.template_filter('format_date')
def format_date(value):
    if not value: return ""
    if isinstance(value, str):
        try: value = datetime.strptime(value, '%Y-%m-%d %H:%M:%S')
        except: return value
    return value.strftime('%d %b %Y, %H:%M')

# --- Routes de l'application ---

@app.route('/')
def index():
    return render_template('login.html')

@app.route('/login', methods=['POST'])
def login():
    username = request.form['username']
    password = request.form['password']
    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    cursor.execute('SELECT * FROM users WHERE username = %s AND password = %s', (username, password))
    user = cursor.fetchone()
    if user:
        session['id_user'] = user['id_users']
        session['username'] = user['username']
        session['user_role'] = user['role']
        return redirect(url_for('accueil'))
    flash("Identifiants incorrects", "danger")
    return redirect(url_for('index'))

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

@app.route('/accueil')
def accueil():
    return render_template('accueil_admin.html')

@app.route('/list_stock')
def list_stock():
    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    cursor.execute('SELECT * FROM products')
    products = cursor.fetchall()
    return render_template('list_stock.html', products=products)

@app.route('/nouvelle_produit', methods=['GET', 'POST'])
def nouvelle_produit():
    if request.method == 'POST':
        data = request.form
        cursor = mysql.connection.cursor()
        try:
            query = """INSERT INTO products (name_products, serie_products, ref_products, marque_products, 
                       family_products, price_enter, price_exit, emplacement, description) 
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)"""
            cursor.execute(query, (data['name_products'], data['serie_products'], data['ref_products'], 
                                  data['marque_products'], data['family_products'], data['price_enter'], 
                                  data['price_exit'], data['emplacement_products'], data['description']))
            mysql.connection.commit()
            flash("Produit ajouté avec succès", "success")
        except Exception as e:
            flash(f"Erreur : {str(e)}", "danger")
        return redirect(url_for('list_stock'))
    return render_template('ajout_produit.html')

@app.route('/commander/<int:id_products>')
def commander(id_products):
    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    cursor.execute('SELECT * FROM products WHERE id_products = %s', (id_products,))
    product = cursor.fetchone()
    return render_template('commander.html', product=product)

@app.route('/commande_attente', methods=['POST'])
def commande_attente():
    id_product = request.form['id_products']
    quantity = request.form['quantity']
    mouv_type = 'entree' if session['user_role'] == 'Magasinier entree' else 'sortie'
    user_source = session.get('id_user')

    cursor = mysql.connection.cursor()
    try:
        # Crucial : user_validate est mis à None (NULL) lors de la création
        query = "INSERT INTO mouvements (products_info, type_mouvements, status_mouvements, quantity, user_source, user_validate) VALUES (%s, %s, 'en attente', %s, %s, NULL)"
        cursor.execute(query, (id_product, mouv_type, quantity, user_source))
        mysql.connection.commit()
        flash("Demande envoyée pour approbation", "info")
    except Exception as e:
        flash(f"Erreur : {str(e)}", "danger")
    return redirect(url_for('list_stock'))

@app.route('/list_entree')
def list_entree():
    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    cursor.execute("SELECT * FROM vue_mouv WHERE type_mouvements = 'entree' ORDER BY date_mouvements DESC")
    return render_template('list_entree.html', products=cursor.fetchall())

@app.route('/list_sortie')
def list_sortie():
    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    cursor.execute("SELECT * FROM vue_mouv WHERE type_mouvements = 'sortie' ORDER BY date_mouvements DESC")
    return render_template('list_sortie.html', products=cursor.fetchall())

@app.route('/valider/<int:id_mouvements>')
def valider(id_mouvements):
    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    try:
        user_validate = session['id_user']
        # 1. Récupérer les infos du mouvement
        cursor.execute('SELECT * FROM mouvements WHERE id_mouvements = %s', (id_mouvements,))
        mouv = cursor.fetchone()
        
        if mouv and mouv['status_mouvements'] == 'en attente':
            # 2. Mettre à jour le stock
            if mouv['type_mouvements'] == 'entree':
                cursor.execute('UPDATE products SET quantity_products = quantity_products + %s WHERE id_products = %s', (mouv['quantity'], mouv['products_info']))
            else:
                cursor.execute('UPDATE products SET quantity_products = quantity_products - %s WHERE id_products = %s', (mouv['quantity'], mouv['products_info']))
            
            # 3. Valider le mouvement
            cursor.execute("UPDATE mouvements SET status_mouvements = 'approuve', user_validate = %s WHERE id_mouvements = %s", (user_validate, id_mouvements))
            mysql.connection.commit()
            print("✅ Mouvement validé et stock mis à jour.")
            flash("Mouvement validé et stock mis à jour", "success")
    except Exception as e:
        print(f"❌ Erreur de validation : {str(e)}")
        flash(f"Erreur de validation : {str(e)}", "danger")
    return redirect(url_for('list_stock'))

@app.route('/gest_users')
def gest_users():
    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    cursor.execute("SELECT * FROM users")
    return render_template('gest_users.html', users=cursor.fetchall())

@app.route('/ajout_user', methods=['POST'])
def ajout_user():
    cursor = mysql.connection.cursor()
    try:
        cursor.execute("INSERT INTO users (username, password, role) VALUES (%s, %s, %s)", 
                       (request.form['username'], request.form['password'], request.form['role']))
        mysql.connection.commit()
        flash("Utilisateur créé", "success")
    except Exception as e:
        flash("Erreur lors de l'ajout", "danger")
    return redirect(url_for('gest_users'))

@app.route('/statistiques')
def statistiques():
    cursor = mysql.connection.cursor(MySQLdb.cursors.DictCursor)
    
    # 1. Valeur totale du stock (Prix d'achat * Quantité)
    cursor.execute("SELECT SUM(quantity_products * price_enter) as total_valeur FROM products")
    valeur_data = cursor.fetchone()
    valeur_totale = valeur_data['total_valeur'] if valeur_data['total_valeur'] else 0

    # 2. Nombre de produits en alerte (stock < 5)
    cursor.execute("SELECT COUNT(*) as alertes FROM products WHERE quantity_products < 5")
    nb_alertes = cursor.fetchone()['alertes']

    # 3. Top 5 des équipements les plus stockés (ex: Routeurs, Câbles)
    cursor.execute("SELECT name_products, quantity_products FROM products ORDER BY quantity_products DESC LIMIT 5")
    top_products = cursor.fetchall()
    
    # Préparation des labels et données pour le graphique
    labels_top = [p['name_products'] for p in top_products]
    values_top = [p['quantity_products'] for p in top_products]

    # 4. Statistiques des mouvements (Entrées vs Sorties)
    cursor.execute("""
        SELECT type_mouvements, COUNT(*) as count 
        FROM mouvements 
        WHERE status_mouvements = 'approuve' 
        GROUP BY type_mouvements
    """)
    mouv_stats = cursor.fetchall()
    
    # On initialise à 0 au cas où une catégorie est vide
    stats_flux = {'entree': 0, 'sortie': 0}
    for s in mouv_stats:
        stats_flux[s['type_mouvements']] = s['count']

    return render_template('statistiques.html', 
                           valeur_totale=valeur_totale, 
                           nb_alertes=nb_alertes,
                           labels_top=labels_top,
                           values_top=values_top,
                           stats_flux=stats_flux)

if __name__ == '__main__':
    init_db(app)
    app.run(debug=True)