from flask import jsonify
from pydantic import ValidationError as PydanticValidationError
from werkzeug.exceptions import HTTPException
from app.utils.response_util import handle_exception
from app.exceptions import EscutasError, DataValidationError 

HTTP_MESSAGES = {
    400: "Não foi possível ler os dados enviados.",
    405: "Método não permitido nesta rota.",
    413: "Os dados enviados são grandes demais.",
    415: "Envie os dados em JSON."
}

def register_error_handlers(app):
    @app.errorhandler(EscutasError)
    def handle_escutas_error(e):
        response = jsonify(e.to_dict())
        response.status_code = e.status_code
        return response

    @app.errorhandler(PydanticValidationError)
    def handle_pydantic_error(e):
        # Filtra apenas os dados seguros (strings/listas) para o JSON não engasgar
        safe_errors = []
        for err in e.errors():
            safe_errors.append({
                "loc": err.get("loc"),
                "msg": err.get("msg"),
                "type": err.get("type")
            })
            
        custom_error = DataValidationError(errors=safe_errors)
        response = jsonify(custom_error.to_dict())
        response.status_code = custom_error.status_code
        return response

    @app.errorhandler(429)
    def ratelimit_handler(e):
        return jsonify({"status": "error", "message": "Você está indo rápido demais!", "description": e.description}), 429

    @app.errorhandler(404)
    def not_found(e):
        return jsonify({"status": "error", "message": "Rota ou recurso não encontrado."}), 404

    # Os demais erros do cliente (JSON inválido, método errado) mantêm o próprio código
    @app.errorhandler(HTTPException)
    def handle_http_error(e):
        message = HTTP_MESSAGES.get(e.code, "Não foi possível atender à requisição.")
        return jsonify({"status": "error", "message": message}), e.code

    app.register_error_handler(Exception, handle_exception)
