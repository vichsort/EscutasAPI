from flask_jwt_extended import verify_jwt_in_request, get_jwt_identity

def optional_viewer_id():
    """
    Id do usuário logado, ou None. Para GETs que não exigem login, mas em que o
    dono vê o que é privado. Token vencido ou inválido conta como anônimo.
    """
    try:
        verify_jwt_in_request(optional=True)
    except Exception:
        return None
    return get_jwt_identity()
