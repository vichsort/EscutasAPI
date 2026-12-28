from app import create_app

# A configuração vem de FLASK_CONFIG; sem ela, vale a de desenvolvimento
app = create_app(None)

if __name__ == '__main__':
    app.run(debug=app.debug)
