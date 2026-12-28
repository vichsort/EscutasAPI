from .auth import auth_bp
from .albums import albums_bp
from .artists import artists_bp
from .reviews import reviews_bp
from .me import me_bp
from .users import users_bp
from .blog import blog_bp
from .interactions import interactions_bp
from .explore import explore_bp
from .search import search_bp
from .tier_playlists import tier_playlists_bp
from .wrapped import wrapped_bp

def register_blueprints(app):
    """Registra todos os blueprints da aplicação."""
    app.register_blueprint(auth_bp)
    app.register_blueprint(albums_bp)
    app.register_blueprint(artists_bp)
    app.register_blueprint(reviews_bp)
    app.register_blueprint(me_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(blog_bp)
    app.register_blueprint(interactions_bp)
    app.register_blueprint(explore_bp)
    app.register_blueprint(search_bp)
    app.register_blueprint(tier_playlists_bp)
    app.register_blueprint(wrapped_bp)