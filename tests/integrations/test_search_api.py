import pytest

def test_busca_rapida_ignora_query_curta(auth_client):
    """
    Se o usuário digitar só 1 letra (ex: 'a'), a API não deve bater no Spotify
    para economizar requisições, retornando uma lista vazia instantaneamente.
    """
    response = auth_client.get('/api/search?q=a')
    data = response.get_json()
    print(data)

    assert response.status_code == 200
    assert data['data'] == []
    assert data['status'] == 'success'


def test_busca_rapida_formata_dados_do_spotify_corretamente(auth_client, mock_spotify):
    """
    Testa se o SearchService está pegando o JSON complexo do Spotify
    e 'achatando' corretamente para o nosso schema SearchResult.
    """
    # 1. Configurando o nosso Dublê (Mock) do Spotify
    # Pegamos o cliente falso que a sua fixture 'mock_spotify' criou
    fake_sp_client = mock_spotify.return_value
    
    # Ensinamos o dublê a devolver um JSON simulado do Spotify quando chamarem .search()
    fake_sp_client.search.return_value = {
        "artists": {
            "items": [{
                "id": "daft_punk_id", 
                "name": "Daft Punk", 
                "images": [{"url": "http://imagem-daft.jpg"}]
            }]
        },
        "albums": {
            "items": [{
                "id": "discovery_id", 
                "name": "Discovery", 
                "images": [{"url": "http://imagem-discovery.jpg"}],
                "artists": [{"id": "daft_punk_id", "name": "Daft Punk"}]
            }]
        },
        "tracks": {
            "items": [{
                "id": "onemoretime_id",
                "name": "One More Time",
                "album": {"id": "discovery_id", "images": [{"url": "http://imagem-musica.jpg"}]},
                "artists": [{"id": "daft_punk_id", "name": "Daft Punk"}]
            }]
        }
    }

    # 2. Fazemos a requisição (o usuário digitou "daft")
    response = auth_client.get('/api/search?q=daft&limit=1')
    data = response.get_json()['data']

    # 3. Verificações (Asserts)
    assert response.status_code == 200
    assert len(data) == 3 # 1 Artista, 1 Álbum, 1 Música

    # Extraindo para checar os tipos
    tipos = {item['type']: item for item in data}

    # Testando o Artista
    assert 'ARTIST' in tipos
    assert tipos['ARTIST']['name'] == "Daft Punk"
    assert tipos['ARTIST']['subtitle'] == "Artista"
    assert tipos['ARTIST']['image_url'] == "http://imagem-daft.jpg"

    # Testando o Álbum
    assert 'ALBUM' in tipos
    assert tipos['ALBUM']['name'] == "Discovery"
    assert tipos['ALBUM']['subtitle'] == "Daft Punk" # O subtitle puxou o nome da banda certinho!
    
    # Testando a Música
    assert 'TRACK' in tipos
    assert tipos['TRACK']['name'] == "One More Time"
    assert tipos['TRACK']['subtitle'] == "Música de Daft Punk"

    # ids usados pelo front para montar o link da menção
    assert tipos['ALBUM']['spotify_artist_id'] == "daft_punk_id"
    assert tipos['TRACK']['spotify_album_id'] == "discovery_id"
    assert tipos['TRACK']['spotify_artist_id'] == "daft_punk_id"


def _resposta_spotify(album_items):
    """JSON mínimo e válido do /search do Spotify, com os álbuns informados."""
    return {
        "artists": {"items": [{"id": "a1", "name": "Artista", "images": []}]},
        "albums": {"items": album_items},
        "tracks": {"items": [{
            "id": "t1", "name": "Faixa",
            "album": {"id": "al1", "images": []},
            "artists": [{"id": "a1", "name": "Artista"}]
        }]}
    }


def test_busca_rapida_item_malformado_nao_derruba_os_demais(auth_client, mock_spotify):
    """
    O Spotify às vezes devolve itens nulos (ou sem algum campo) na lista.
    Um item ruim deve ser descartado sozinho, sem sumir com o resto da busca.
    """
    from app.extensions import cache
    cache.clear()

    album_ok = {"id": "al1", "name": "Album Bom", "images": [], "artists": [{"id": "a1", "name": "Artista"}]}
    album_sem_artistas = {"id": "al2", "name": "Album Ruim", "images": []}
    mock_spotify.return_value.search.return_value = _resposta_spotify([None, album_sem_artistas, album_ok])

    response = auth_client.get('/api/search?q=malformado')
    data = response.get_json()['data']

    assert response.status_code == 200
    assert [(i['type'], i['name']) for i in data] == [
        ('ARTIST', 'Artista'),
        ('ALBUM', 'Album Bom'),
        ('TRACK', 'Faixa'),
    ]


def test_busca_rapida_falha_do_spotify_nao_fica_em_cache(auth_client, mock_spotify):
    """
    Se o Spotify falhar, a busca volta vazia, mas essa falha NÃO pode ficar
    no cache: a próxima busca com o mesmo termo precisa tentar de novo.
    """
    from app.extensions import cache
    cache.clear()

    fake_sp = mock_spotify.return_value
    fake_sp.search.side_effect = Exception("Spotify fora do ar")

    primeira = auth_client.get('/api/search?q=instavel')
    assert primeira.status_code == 200
    assert primeira.get_json()['data'] == []

    album_ok = {"id": "al1", "name": "Album Bom", "images": [], "artists": [{"id": "a1", "name": "Artista"}]}
    fake_sp.search.side_effect = None
    fake_sp.search.return_value = _resposta_spotify([album_ok])

    segunda = auth_client.get('/api/search?q=instavel')
    assert len(segunda.get_json()['data']) == 3
    assert fake_sp.search.call_count == 2