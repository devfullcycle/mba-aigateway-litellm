"""
Classificação de ticket de suporte via LiteLLM Proxy.

Arquitetura demonstrada:

    Aplicação Python  ->  LiteLLM Proxy  ->  OpenAI ou Anthropic (fallback)

Ponto didático deste exemplo (o limite do fallback técnico):
- O FALLBACK TÉCNICO responde a pergunta "foi possível tentar outro caminho?".
  Isso é resolvido no Proxy: se o provider principal falhar, ele tenta o backup.
- A VALIDAÇÃO DA RESPOSTA responde a outra pergunta: "o resultado serve para o
  caso de uso?". Uma resposta HTTP 200 ainda pode ser inválida para a regra do
  produto (JSON malformado, categoria inválida, confiança baixa...).
- Essa decisão ainda pertence à APLICAÇÃO, não ao Proxy.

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

# Limite de confiança abaixo do qual o ticket deveria ir para revisão humana.
CONFIDENCE_THRESHOLD = 0.7

# Mensagem padrão caso nenhuma seja passada na linha de comando.
DEFAULT_MESSAGE = "Fui cobrado duas vezes na minha assinatura e quero resolver isso."

# O system prompt exige resposta ESTRITAMENTE em JSON, no formato esperado.
SYSTEM_PROMPT = (
    "Você é um classificador de tickets de suporte. "
    "Responda ESTRITAMENTE em JSON válido, sem texto fora do JSON, "
    "exatamente neste formato: "
    '{"category":"billing|technical|account|other","confidence":0.0,'
    '"reason":"explicação curta"}. '
    "category deve ser uma de: billing, technical, account, other. "
    "confidence deve ser um número entre 0.0 e 1.0."
)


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

    # --- A partir daqui, a APLICAÇÃO decide se a resposta serve ao fluxo ---
    # O fallback técnico só garante que houve uma tentativa (status 200).
    # A validação abaixo é quem garante que o resultado é utilizável.

    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        print("Resposta INVÁLIDA: o JSON não pôde ser interpretado.")
        print("O fallback técnico pode ter funcionado, mas a resposta não "
              "serve para o fluxo.")
        return

    # 4. campos obrigatórios existem?
    if not all(k in data for k in ("category", "confidence", "reason")):
        print("Resposta INVÁLIDA: faltam campos obrigatórios.")
        print("O fallback técnico pode ter funcionado, mas a resposta não "
              "serve para o fluxo.")
        return

    # 5. category está nas categorias permitidas?
    if data["category"] not in ALLOWED_CATEGORIES:
        print(f"Resposta INVÁLIDA: categoria '{data['category']}' não permitida.")
        print("O fallback técnico pode ter funcionado, mas a resposta não "
              "serve para o fluxo.")
        return

    # 6. confidence é número?
    if not isinstance(data["confidence"], (int, float)) or isinstance(
        data["confidence"], bool
    ):
        print("Resposta INVÁLIDA: 'confidence' não é um número.")
        print("O fallback técnico pode ter funcionado, mas a resposta não "
              "serve para o fluxo.")
        return

    # Resposta válida: imprime categoria, confiança e motivo.
    print("Resposta VÁLIDA para o fluxo:")
    print(f"  Categoria: {data['category']}")
    print(f"  Confiança: {data['confidence']}")
    print(f"  Motivo:    {data['reason']}")

    # 7. confiança baixa -> deveria ir para revisão humana.
    if data["confidence"] < CONFIDENCE_THRESHOLD:
        print()
        print(f"Confiança abaixo de {CONFIDENCE_THRESHOLD}: este ticket deveria "
              "ir para REVISÃO HUMANA.")


if __name__ == "__main__":
    main()
