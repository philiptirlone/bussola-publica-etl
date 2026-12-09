# ==============================================================================
# 1. OS IMPORTS (A caixa de ferramentas do nosso código)
# ==============================================================================
# O Python vem bem simples de fábrica. Com o comando "import", trazemos
# ferramentas prontas para não precisarmos reinventar a roda:

import os       # Serve para lidar com pastas e caminhos do Windows (ex: juntar "data" e "raw")
import json     # Serve para ler e salvar arquivos no formato JSON (o formato que a API entrega)
import time     # Serve para dar pequenas pausas (em segundos) entre uma chamada e outra
import logging  # Serve para exibir mensagens bonitas com horário no terminal enquanto o robô roda
from datetime import datetime, timedelta  # Serve para pegar a data de hoje e fazer contas (ex: hoje - 7 dias)
import requests # É o "navegador" do Python: faz chamadas na internet (GET) igual fizemos no Postman

# ==============================================================================
# 2. CONFIGURAÇÕES INICIAIS (Constantes)
# ==============================================================================
# Configura como as mensagens de andamento vão aparecer no seu terminal:
# Ex: "19:30:05 [INFO] Buscando /deputados..."
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S"
)

# Guardamos o endereço fixo da API e o caminho da pasta onde salvaremos os arquivos
BASE_URL = "https://dadosabertos.camara.leg.br/api/v2"
RAW_DIR = os.path.join("data", "raw")  # Cria o caminho seguro "data\raw" no Windows


# ==============================================================================
# 3. FUNÇÃO DE EXTRAÇÃO (O robô que busca os dados e vira as páginas)
# ==============================================================================
# "def" cria uma função (um bloco de tarefas reutilizável).
# Ela recebe o nome do endpoint (ex: "deputados") e filtros opcionais (ex: datas).
def extrair_endpoint(endpoint: str, params: dict = None) -> list:
    url = f"{BASE_URL}/{endpoint}"       # Monta o link: https://.../api/v2/deputados
    headers = {"Accept": "application/json"}  # Avisa a API que queremos resposta em JSON
    todos_registros = []                 # Lista vazia onde vamos juntar todos os resultados
    pagina = 1                           # Contador para sabermos em qual página estamos

    # Pede 100 itens por página (máximo da API) para terminar mais rápido
    query_params = {"itens": 100}
    if params:
        query_params.update(params)      # Se passarmos datas, adiciona elas aqui

    # "while url:" significa: ENQUANTO existir um endereço de página para visitar, continue!
    while url:
        # "try / except" é uma rede de segurança: se a internet cair ou a API der erro,
        # o programa não trava de forma feia; ele captura o erro e avisa no terminal.
        try:
            logging.info(f"Buscando /{endpoint} (Página {pagina})...")

            # Faz a chamada GET na internet (igual ao botão "Send" do Postman)
            response = requests.get(
                url,
                headers=headers,
                params=query_params if pagina == 1 else None,  # Só manda filtros na pág 1; as próximas já vêm no link
                timeout=15  # Se a API demorar mais de 15 segundos para responder, desiste e avisa
            )
            response.raise_for_status()  # Verifica se deu status 200 (OK). Se deu erro (400, 500), pula para o "except"
            payload = response.json()    # Transforma a resposta da internet em um dicionário Python

            # Pega a lista que está dentro da chave "dados" e junta na nossa lista geral
            dados = payload.get("dados", [])
            todos_registros.extend(dados)

            # Olha no final do JSON na chave "links" se existe uma próxima página ("rel": "next")
            links = payload.get("links", [])
            next_url = next((link["href"] for link in links if link.get("rel") == "next"), None)

            url = next_url    # Atualiza a URL para a próxima página (se não houver mais, vira None e o loop para)
            pagina += 1       # Soma +1 no contador de páginas
            time.sleep(0.2)   # Espera 0,2 segundos para ser educado com o servidor da Câmara

        except Exception as erro:
            logging.error(f"Erro ao buscar /{endpoint}: {erro}")
            break  # Sai do loop em caso de erro

    logging.info(f"Concluído /{endpoint}: {len(todos_registros)} registros coletados.")
    return todos_registros


# ==============================================================================
# 4. FUNÇÃO PARA SALVAR NO COMPUTADOR (Camada Raw / Bruta)
# ==============================================================================
def salvar_json_bruto(dados: list, nome_arquivo: str) -> None:
    os.makedirs(RAW_DIR, exist_ok=True)  # Garante que a pasta "data/raw" existe
    caminho = os.path.join(RAW_DIR, nome_arquivo)  # Ex: data\raw\deputados_raw.json

    # Abre (ou cria) o arquivo no modo escrita ("w") com acentuação brasileira ("utf-8")
    with open(caminho, "w", encoding="utf-8") as f:
        # Grava os dados formatados e bonitos (indent=2) dentro do arquivo
        json.dump(dados, f, ensure_ascii=False, indent=2)

    logging.info(f"Arquivo salvo em: {caminho}")


# ==============================================================================
# 5. FUNÇÃO PRINCIPAL (O maestro que coordena tudo na ordem certa)
# ==============================================================================
def main():
    # Calcula a data de hoje e a data de 30 dias atrás
    hoje = datetime.now().date()
    trinta_dias_atras = hoje - timedelta(days=30)

    filtro_datas = {
        "dataInicio": trinta_dias_atras.strftime("%Y-%m-%d"),
        "dataFim": hoje.strftime("%Y-%m-%d"),
    }

    logging.info(f"Iniciando extração (Período: {filtro_datas['dataInicio']} a {filtro_datas['dataFim']})")

    # Passo A: Baixa os cadastros gerais (não precisam de filtro de data)
    deputados = extrair_endpoint("deputados")
    salvar_json_bruto(deputados, "deputados_raw.json")

    partidos = extrair_endpoint("partidos")
    salvar_json_bruto(partidos, "partidos_raw.json")

    # Passo B: Baixa os eventos dos últimos 7 dias (usam o filtro_datas)
    proposicoes = extrair_endpoint("proposicoes", params=filtro_datas)
    salvar_json_bruto(proposicoes, "proposicoes_raw.json")

    votacoes = extrair_endpoint("votacoes", params=filtro_datas)
    salvar_json_bruto(votacoes, "votacoes_raw.json")

    logging.info("Extração finalizada com sucesso!")


# ==============================================================================
# 6. PONTO DE PARTIDA DO PYTHON
# ==============================================================================
# Esta linha padrão do Python diz: "Quando eu mandar rodar este arquivo no terminal,
# comece executando a função main() lá de cima".
if __name__ == "__main__":
    main()