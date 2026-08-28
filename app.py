from flask import Flask
from routes.inventario import inventario_bp
from routes.vender import vender_bp
from routes.historial_movimiento import historial_bp
from routes.reportes import reportes_bp
app = Flask(__name__, template_folder='templates', static_folder='static')
app.secret_key = 'orvstock_secret_key_2024'

# Registrar blueprints
app.register_blueprint(inventario_bp)
app.register_blueprint(vender_bp)
app.register_blueprint(historial_bp)
app.register_blueprint(reportes_bp)

if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=True
    )

