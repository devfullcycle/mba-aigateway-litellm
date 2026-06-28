"""
Exemplo mínimo de aplicação chamando o LiteLLM Proxy.

Arquitetura demonstrada:

    Aplicação Python  ->  LiteLLM Proxy  ->  OpenAI

Pontos importantes:
1. A aplicação NÃO chama mais a OpenAI diretamente.
2. A aplicação chama o LiteLLM Proxy (via HTTP, em http://localhost:4000).
3. O modelo usado pela aplicação é um nome INTERNO da gateway: "developer-assistant".
   (A aplicação não sabe qual modelo real está por trás — isso é decidido no proxy.)

Usamos o SDK da OpenAI apenas como um client HTTP compatível com a API OpenAI.
Nenhum framework, nenhum SDK do LiteLLM é usado aqui.
"""

import os
import sys

from dotenv import load_dotenv
from openai import OpenAI

# Carrega variáveis do .env (LITELLM_MASTER_KEY etc.)
load_dotenv()

# Nome INTERNO do modelo, exposto pela gateway (não é "gpt-4.1-mini" aqui!)
MODEL = "developer-assistant"

# Pergunta padrão caso nenhuma seja passada na linha de comando
DEFAULT_QUESTION = (
    "O que é uma AI Gateway e por que ela é importante em aplicações com IA?"
)

SYSTEM_PROMPT = (
    "Você é um arquiteto de software explicando IA para desenvolvedores. "
    "Responda de forma didática, prática e objetiva. O tema é AI Gateway. "
    "Explique o conceito conectando com problemas reais de aplicações que "
    "chamam modelos de IA em produção. Responda com 2 parágrafos."
)


def main() -> None:
    # O client aponta para o LiteLLM Proxy, NÃO para api.openai.com.
    # base_url = endereço do proxy; api_key = master key local do proxy.
    client = OpenAI(
        base_url="http://localhost:4000",
        api_key=os.environ["LITELLM_MASTER_KEY"],
    )

    # Pergunta vinda da linha de comando, ou a padrão
    question = " ".join(sys.argv[1:]).strip() or DEFAULT_QUESTION

    # Chamada compatível com a API OpenAI, mas resolvida pelo proxy.
    # Note que usamos o nome interno "developer-assistant".
    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": question},
        ],
    )

    print(f"Modelo:   {MODEL}")
    print(f"Pergunta: {question}")
    print()
    print("Resposta:")
    print(response.choices[0].message.content)


if __name__ == "__main__":
    main()