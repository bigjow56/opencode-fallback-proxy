# DeepSeek Fallback Proxy (Zero Dependências)

Um proxy local em Python puro (**sem `pip install`**) que une várias APIs gratuitas do **DeepSeek** em um único endereço OpenAI-compatible (`http://127.0.0.1:8080/v1`).

Se um provedor bater limite (`HTTP 429`), erro de prompt grande (`HTTP 400`) ou ficar fora do ar, o proxy **troca sozinho para o próximo provedor da lista** — sem você precisar ficar trocando modelo no OpenCode, Cline, Roo Code ou qualquer outro app.

---

## Como funciona

```text
OpenCode / Cline / Seu App
          │
          ▼  (envia tudo para http://127.0.0.1:8080/v1)
┌──────────────────────────┐
│   fallback_proxy.py      │
│  • Lê chaves do .env     │
│  • Lê ordem de           │
│    providers.json        │
│  • Suporte a streaming   │
│  • Cooldown de 45s       │
│    quando recebe HTTP 429│
└──────────────────────────┘
   │        │        │        │
   ▼        ▼        ▼        ▼
1º Token  2º Sand  3º Orca  4º Open
Harbor    Base     Router   Router
(200 OK)  (backup) (backup) (:free)
```

- **Troca transparente:** o seu app acha que está falando com um único modelo chamado `deepseek-fallback`.
- **Ordem dinâmica:** alterou a ordem no `providers.json`? Já vale na próxima mensagem, **sem reiniciar**.
- **Cooldown inteligente:** se um provedor retornar `HTTP 429` (rate limit), ele vai para o final da fila por **45 segundos** para não atrasar as próximas mensagens.
- **Zero dependências:** usa apenas a biblioteca padrão do **Python 3**.

---

## Pré-requisitos

- **Python 3.10+** instalado ([python.org](https://www.python.org/downloads/) — no Windows, marque *"Add Python to PATH"*).
- Pelo menos **1 conta gratuita** em algum dos provedores suportados:
  - **Token Harbor:** https://tokenharbor.ai (`TOKENHARBOR_API_KEY`)
  - **SandBase:** https://sandbase.ai (`SANDBASE_API_KEY`)
  - **OrcaRouter:** https://orcarouter.ai (`ORCAROUTER_API_KEY`)
  - **OpenRouter (opcional — roteador automático `openrouter/free`):** https://openrouter.ai/models?max_price=0 (`OPENROUTER_API_KEY`)
  - **DeepSeek oficial (opcional / pago):** https://platform.deepseek.com (`DEEPSEEK_API_KEY`)

> **Importante:** não existe "chave grátis" separada. Você gera a API key normal da sua conta, e o que decide se é grátis é o nome do modelo terminar em `:free`, `-free` ou usar `openrouter/free` (já configurado no `providers.json`).

> **Privacidade:** em rotas gratuitas de provedores terceiros (como o tier grátis do Token Harbor), prompts e respostas podem ser retidos para melhoria de serviço. Use este setup para estudos, protótipos e projetos pessoais — **nunca envie senhas, `.env` ou código sigiloso de empresa**.

---

## Passo a passo (3 minutos)

### 1. Criar seu arquivo `.env`
Copie `.env.example` para `.env` (no Windows, basta duplicar e renomear para `.env`):

```powershell
# Windows (PowerShell)
Copy-Item .env.example .env
```

```bash
# Linux / macOS / WSL
cp .env.example .env
```

Abra o `.env` e cole suas chaves (sem aspas). **Deixe em branco** os provedores que você não usa — o proxy ignora automaticamente.

### 2. Iniciar o proxy

- **Windows:** dê **duplo clique** em `iniciar_fallback.bat`.
- **Linux / macOS / WSL:**
  ```bash
  chmod +x iniciar_fallback.sh
  ./iniciar_fallback.sh
  ```
- **Ou direto pelo terminal:**
  ```bash
  python fallback_proxy.py
  ```

Deixe essa janela minimizada enquanto usa seu app de IA.

### 3. Confirmar que está no ar
Abra no navegador: `http://127.0.0.1:8080/health`

Se aparecer `"status": "ok"` e a lista dos seus `active_providers`, está tudo pronto!

---

## Conectar no OpenCode Desktop

1. Abra (ou crie) o arquivo de configuração do OpenCode:
   - **Windows:** `%USERPROFILE%\.config\opencode\opencode.json`
   - **Linux / macOS:** `~/.config/opencode/opencode.json`
2. Adicione o bloco que está em `opencode.example.json`.
3. Feche e abra o OpenCode Desktop e selecione **`DeepSeek Flash (Auto-Fallback)`**.

### Conectar em qualquer outro cliente OpenAI-compatible
- **Base URL:** `http://127.0.0.1:8080/v1`
- **API Key:** `local-fallback` *(qualquer texto não-vazio)*
- **Model:** `deepseek-fallback`

---

## Como mudar a ordem ou adicionar novos provedores

Edite o arquivo `providers.json`. Os provedores são tentados **de cima para baixo**:

```json
{
  "name": "meu-provedor",
  "base_url": "https://api.exemplo.com/v1",
  "api_key_env": "MEU_PROVEDOR_API_KEY",
  "model": "nome-do-modelo-aqui"
}
```

Depois adicione `MEU_PROVEDOR_API_KEY=...` no `.env` e reinicie o proxy (se só mudou a ordem de chaves já existentes, nem precisa reiniciar).

---

## Rodar automaticamente ao ligar o Windows (opcional)

1. Pressione `Win + R`.
2. Digite `shell:startup` e pressione Enter.
3. Crie um **atalho** do `iniciar_fallback.bat` dentro dessa pasta.

---

## Resolução de problemas

| Erro | Causa | Como resolver |
|---|---|---|
| `ECONNREFUSED` | O proxy não está rodando | Abra o `iniciar_fallback.bat` e deixe a janela minimizada |
| `HTTP 429` em um provedor | Rate limit temporário do free tier | Normal! O proxy pula para o próximo e coloca o provedor em cooldown de 45s |
| `HTTP 400` (`prompt is longer...`) | Conversa grande demais para o tier grátis | Abra uma conversa nova ou peça um resumo em `.md` antes |
| `HTTP 404` | O provedor mudou ou desativou o modelo `:free` | Confira o `/v1/models` do provedor e atualize o campo `model` no `providers.json` |
| `Nenhum provedor configurado` | `.env` vazio ou não renomeado | Copie `.env.example` para `.env` e preencha ao menos uma chave |

---

## Segurança

- **NUNCA compartilhe seu arquivo `.env`** em prints, vídeos, Discord ou GitHub.
- O arquivo `.gitignore` já bloqueia o `.env` para evitar vazamento acidental em repositórios Git.
- Este proxy escuta apenas em `127.0.0.1` (só o seu próprio computador consegue acessá-lo).
