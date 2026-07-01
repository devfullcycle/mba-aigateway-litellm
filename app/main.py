"""
Classificação de ticket de suporte via LiteLLM Proxy.

Arquitetura demonstrada:

    Aplicação Python  ->  LiteLLM Proxy  ->  OpenAI ou Anthropic (fallback)

Ponto didático deste exemplo (o limite do fallback técnico):
- O FALLBACK TÉCNICO responde "foi possível tentar outro caminho?". Isso é
  resolvido no Proxy: se o provider principal falhar, ele tenta o backup.
- Mas TER fallback não basta se o modelo de backup é FRACO. Ele responde
  (HTTP 200), porém entrega algo que NÃO cumpre o contrato da aplicação —
  aqui, o backup desobedece o formato pedido (JSON puro) e a resposta é
  inutilizável para o fluxo de negócio.
- Quem percebe isso é a APLICAÇÃO, não o Proxy.

A aplicação só conhece o nome interno da gateway: "support-ticket-classifier".
Ela não chama o backup diretamente nem importa SDKs nativos dos providers.
"""

import json
import os
import sys

from dotenv import load_dotenv
from openai import OpenAI

# Carrega variáveis do .env (LITELLM_MASTER_KEY etc.)
load_dotenv()

# Capacidade interna da gateway. A app NÃO chama o backup diretamente —
# o fallback técnico (se houver) é resolvido dentro do Proxy.
MODEL = "support-ticket-classifier"

# Categorias permitidas pela regra do produto.
ALLOWED_CATEGORIES = {"billing", "technical", "account", "other"}

# Mensagem padrão caso nenhuma seja passada na linha de comando.
# É a MESMA mensagem nos dois cenários (provider primário no ar OU em fallback).
# O ticket é claro (billing). O que muda no resultado é a QUALIDADE de quem
# responde: o modelo forte devolve JSON puro (passa); o backup fraco desobedece
# o formato pedido e quebra o contrato. Mesmo input, saída inutilizável.
DEFAULT_MESSAGE = "Fui cobrado duas vezes na minha assinatura e quero resolver isso."

# O system prompt exige resposta ESTRITAMENTE em JSON puro, no formato esperado.
SYSTEM_PROMPT = (
    "Você é um classificador de tickets de suporte. "
    "Responda ESTRITAMENTE em JSON válido, sem texto fora do JSON, "
    "SEM blocos de código markdown e SEM crases (```). "
    "Responda apenas com o objeto JSON puro, "
    "exatamente neste formato: "
    '{"category":"billing|technical|account|other","reason":"explicação curta"}. '
    "category deve ser uma de: billing, technical, account, other."
)


def contrato_quebrado(raw):
    """Verifica se a resposta cumpre o contrato da aplicação.

    Retorna None se estiver tudo certo, ou uma string dizendo EXATAMENTE o que
    quebrou. É aqui que fica evidente o limite do fallback: o backup fraco
    responde, mas viola o contrato.
    """
    if not isinstance(raw, str) or not raw.strip():
        return "a resposta veio vazia."

    # O prompt pediu JSON PURO. O modelo fraco costuma embrulhar em markdown.
    if raw.lstrip().startswith("```"):
        return "não é JSON puro — veio embrulhada em markdown/crases (```)."

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        return f"não é JSON válido ({e.msg})."

    if not isinstance(data, dict):
        return "não é um objeto JSON."
    if "category" not in data:
        return "falta o campo obrigatório 'category'."
    if data["category"] not in ALLOWED_CATEGORIES:
        return f"categoria '{data['category']}' não é permitida."

    return None  # contrato cumprido


def main() -> None:
    # O client aponta para o LiteLLM Proxy, NÃO para o provider.
    client = OpenAI(
        base_url="http://localhost:4000",
        api_key=os.environ["LITELLM_MASTER_KEY"],
    )

    # Mensagem de suporte vinda da linha de comando, ou a padrão.
    message = " ".join(sys.argv[1:]).strip() or DEFAULT_MESSAGE

    # Chamada à capacidade interna. Se o provider principal falhar, o Proxy
    # já pode ter usado o backup — mas isso é transparente para a aplicação.
    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": message},
        ],
    )

    raw = response.choices[0].message.content

    print(f"Modelo interno: {MODEL}")
    print(f"Mensagem:       {message}")
    print()
    print("Resposta crua do modelo:")
    print(raw)
    print()

    # --- A APLICAÇÃO decide se a resposta serve ao fluxo ---
    # O fallback técnico só garante que houve uma tentativa (status 200).
    problema = contrato_quebrado(raw)
    if problema:
        print(f"QUEBROU: {problema}")
        print()
        print("O fallback respondeu (HTTP 200), mas o modelo de backup é fraco:")
        print("ter fallback não adianta se a resposta não serve para o fluxo.")
        return

    data = json.loads(raw)
    print("Resposta VÁLIDA para o fluxo:")
    print(f"  Categoria: {data['category']}")
    print(f"  Motivo:    {data.get('reason', '')}")


if __name__ == "__main__":
    main()
