import os
import json
import time
import logging
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from google import genai
from google.genai import types

# 1. Configura as mensagens de acompanhamento no terminal
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S"
)

# 2. Carrega as senhas e chaves do arquivo .env
load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

if not DATABASE_URL or not GEMINI_API_KEY:
    raise ValueError("Erro: Verifique se DATABASE_URL e GEMINI_API_KEY estão preenchidos no arquivo .env")

# 3. Inicializa a conexão com o banco Supabase e com a IA do Google Gemini
engine = create_engine(DATABASE_URL)
client = genai.Client(api_key=GEMINI_API_KEY)

TEMAS_PERMITIDOS = [
    "Tributário",
    "Tecnologia e IA",
    "Saúde",
    "Trabalho",
    "Meio Ambiente",
    "Infraestrutura",
    "Segurança Pública",
    "Educação",
    "Economia e Finanças",
    "Outros"
]


def preparar_colunas_ia():
    """Garante que as colunas 'tema_ia' e 'resumo_executivo' existam na tabela fato_proposicoes."""
    sql_alter = text("""
        ALTER TABLE fato_proposicoes
        ADD COLUMN IF NOT EXISTS tema_ia VARCHAR(100),
        ADD COLUMN IF NOT EXISTS resumo_executivo TEXT;
    """)
    with engine.begin() as conn:
        conn.execute(sql_alter)
    logging.info("Colunas 'tema_ia' e 'resumo_executivo' verificadas no banco.")


def classificar_e_resumir(ementa: str) -> dict:
    """Envia a ementa para o Gemini com tentativas automáticas em caso de 503 ou 429."""
    prompt = f"""
    Você é um analista sênior de relações governamentais da consultoria Bússola Pública.
    Analise a ementa legislativa abaixo e retorne APENAS um JSON válido com duas chaves:
    1. "tema": Escolha EXATAMENTE UMA opção desta lista: {', '.join(TEMAS_PERMITIDOS)}.
    2. "resumo": Escreva um resumo executivo objetivo de no máximo 3 linhas explicando o que muda na prática e qual o impacto para empresas ou cidadãos.

    Ementa: "{ementa}"
    """

    modelos_para_tentar = ["gemini-3.5-flash-lite", "gemini-4-hydrogen"]

    for tentativa in range(1, 4):
        modelo_atual = modelos_para_tentar[0] if tentativa < 3 else modelos_para_tentar[1]
        try:
            response = client.models.generate_content(
                model=modelo_atual,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.2
                )
            )
            return json.loads(response.text)

        except Exception as erro:
            msg = str(erro)
            if "503" in msg or "429" in msg:
                espera = 15 * tentativa
                logging.warning(f"Servidor ocupado ou limite atingido ({modelo_atual}). Aguardando {espera}s para tentar novamente (tentativa {tentativa}/3)...")
                time.sleep(espera)
            else:
                raise erro

    raise RuntimeError("Não foi possível obter resposta do Gemini após 3 tentativas.")


def main():
    logging.info("Iniciando enriquecimento com IA (Camada Gemini)...")
    preparar_colunas_ia()

    query_busca = text("""
        SELECT id, sigla_tipo, numero, ano, ementa
        FROM fato_proposicoes
        WHERE tema_ia IS NULL AND ementa IS NOT NULL
        LIMIT 10;
    """)

    with engine.connect() as conn:
        proposicoes = conn.execute(query_busca).fetchall()

    if not proposicoes:
        logging.info("Nenhuma proposição pendente encontrada para classificar!")
        return

    logging.info(f"Encontradas {len(proposicoes)} proposições para processar neste lote de teste.")

    sql_update = text("""
        UPDATE fato_proposicoes
        SET tema_ia = :tema, resumo_executivo = :resumo
        WHERE id = :id;
    """)

    for prop in proposicoes:
        prop_id, tipo, numero, ano, ementa = prop
        try:
            logging.info(f"Analisando {tipo} {numero}/{ano} (ID: {prop_id})...")
            resultado = classificar_e_resumir(ementa)

            tema = resultado.get("tema", "Outros")
            resumo = resultado.get("resumo", "")

            with engine.begin() as conn:
                conn.execute(sql_update, {
                    "tema": tema,
                    "resumo": resumo,
                    "id": prop_id
                })

            logging.info(f" -> Tema: [{tema}] | Resumo salvo com sucesso!")
            time.sleep(13)  # Respeita o limite gratuito por minuto

        except Exception as e:
            logging.error(f"Erro ao processar proposição {prop_id}: {e}")

    logging.info("Lote de teste da Etapa 4 finalizado!")


if __name__ == "__main__":
    main()