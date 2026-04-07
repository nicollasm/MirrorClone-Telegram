# ⚡ MirrorClone Telegram

> **O clonador de canais Telegram mais profissional, estável e seguro de 2026.**
> Construído com Python 3.12 + Telethon + CustomTkinter.

![Python](https://img.shields.io/badge/Python-3.12+-blue?logo=python)
![Telethon](https://img.shields.io/badge/Telethon-1.36+-red?logo=telegram)
![License](https://img.shields.io/badge/License-MIT-green)

---

## ✨ Funcionalidades

| Recurso | Descrição |
|---|---|
| 📸 **Clonagem Seletiva** | Apenas fotos e vídeos — texto puro é ignorado automaticamente |
| 🎞️ **Suporte a Álbuns** | Grupos de mídia enviados como álbum completo |
| 📡 **Modo Live** | Monitora novas mensagens em tempo real |
| 📜 **Histórico Completo** | Varre até 25.000+ mídias do passado |
| ↩️ **Resume Inteligente** | Retoma de onde parou após interrupção |
| 🔐 **2FA Completo** | Suporte total a verificação em dois fatores |
| 👥 **Múltiplas Contas** | Rotação automática para reduzir risco de ban |
| 🛡️ **Anti-Ban Enterprise** | Delays adaptativos + FloodWait handler + score de risco |
| 🌐 **Proxy** | SOCKS5 e MTProxy por conta |
| 🎨 **GUI Premium** | Interface dark moderna com stats em tempo real |

---

## 📦 Instalação

### 1. Pré-requisitos

- Python 3.12 ou superior: https://www.python.org/downloads/
- pip atualizado

### 2. Clone o repositório

```bash
git clone https://github.com/seu-usuario/MirrorClone-Telegram.git
cd MirrorClone-Telegram
```

### 3. Instale as dependências

```bash
pip install -r requirements.txt
```

> 💡 **Recomendado**: Use um ambiente virtual:
> ```bash
> python -m venv venv
> source venv/bin/activate  # Linux/Mac
> venv\Scripts\activate     # Windows
> pip install -r requirements.txt
> ```

### 4. Configure as credenciais

```bash
cp .env.example .env
```

Edite o `.env` com seu `API_ID` e `API_HASH` (veja a seção abaixo).

### 5. Execute

```bash
python main.py
```

---

## 🔑 Como Obter API_ID e API_HASH

> ⚠️ **NUNCA compartilhe** seu API_ID/API_HASH. Eles são vinculados à sua conta Telegram.

1. Acesse: **https://my.telegram.org/auth**
2. Faça login com seu número de telefone
3. Clique em **"API development tools"**
4. Clique em **"Create new application"**
5. Preencha qualquer nome/descrição (ex: "MyApp" e "Desktop")
6. Copie o **`api_id`** (número) e **`api_hash`** (string)
7. Cole no arquivo `.env` ou na aba "Configurações Avançadas" da GUI

---

## 🚀 Como Usar

### Fluxo Rápido

```
1. Abra o app → python main.py
2. Aba "Contas" → Adicionar Conta → siga o fluxo de login
3. Aba "Configurações" → Novo Job → defina origem e destino
4. Aba "Dashboard" → selecione o job e a conta → Iniciar Clonagem
```

### Adicionando uma Conta

1. Vá para a aba **👤 Contas**
2. Clique em **➕ Adicionar Conta**
3. Informe seu `API ID` e `API Hash`
4. Digite o número de telefone com código do país (ex: `+5511999999999`)
5. Clique em **📱 Enviar Código SMS**
6. Digite o código recebido no Telegram
7. Se a conta tiver 2FA, informe a senha na etapa seguinte
8. ✅ Conta adicionada!

### Criando um Job de Clonagem

1. Vá para a aba **⚙️ Configurações**
2. Clique em **➕ Novo Job**
3. Preencha:
   - **Canal Origem**: `@username` ou ID como `-100123456789`
   - **Canal Destino**: onde as mídias serão enviadas
   - **Modo**: Histórico, Live ou Ambos
4. Ajuste as configurações anti-ban (ou deixe os padrões)
5. Clique em **💾 Salvar Job**

### Iniciando a Clonagem

1. Vá para a aba **📊 Dashboard**
2. Selecione o **Job** criado
3. Selecione a **Conta** a usar
4. Clique em **▶ Iniciar Clonagem**
5. Acompanhe o progresso em tempo real

---

## ⚙️ Configurações Anti-Ban

| Parâmetro | Padrão | Descrição |
|---|---|---|
| Batch Size | 500 | Mídias por lote antes de pausar |
| Delay Base | 1.2s | Delay entre cada envio |
| Variação ±s | 0.8s | Jitter aleatório no delay |
| Pausa Mín. | 30s | Pausa mínima entre batches |
| Pausa Máx. | 90s | Pausa máxima entre batches |
| Limit/hora | 200 | Mídias por hora (0 = ilimitado) |
| Contas Paralelas | 3 | Contas simultâneas |

### 🛡️ Dicas Anti-Ban

1. **Comece devagar**: Use delays altos (2-3s) nas primeiras clonagens
2. **Múltiplas contas**: Distribua o trabalho entre 2-3 contas diferentes
3. **Respeite o FloodWait**: O sistema para automaticamente quando o Telegram pede
4. **Evite horários de pico**: Clone em horários de baixo tráfego
5. **Não exagere**: O limite prático seguro é ~150-200 mídias/hora por conta
6. **Use proxy**: MTProxy é mais estável para contas com restrições geográficas
7. **Monitore o Score de Risco**: Se passar de 70%, pause e descanse a conta

### ❌ O Que NÃO Fazer

- Não clone com 0 delay (ban garantido)
- Não use a mesma conta para múltiplos canais simultâneos
- Não ignore alertas de FloodWait
- Não use contas recém-criadas (menos de 2 semanas)

---

## 🏗️ Estrutura do Projeto

```
MirrorClone-Telegram/
├── main.py                    # Ponto de entrada
├── requirements.txt           # Dependências Python
├── .env.example               # Template de variáveis de ambiente
├── .env                       # Suas credenciais (NÃO commite!)
├── README.md
│
├── config/
│   ├── __init__.py
│   └── settings.py            # Constantes e configurações globais
│
├── core/
│   ├── __init__.py
│   ├── db.py                  # Banco SQLite (contas, jobs, logs)
│   ├── account_manager.py     # Gerenciamento de sessões Telethon
│   └── cloner.py              # Motor de clonagem principal
│
├── utils/
│   ├── __init__.py
│   ├── anti_ban.py            # Delays, FloodWait, rate limiting
│   └── filters.py             # Filtros de mídia elegível
│
├── gui/
│   ├── __init__.py
│   ├── app.py                 # Janela principal + asyncio bridge
│   ├── components.py          # Widgets reutilizáveis
│   ├── tab_dashboard.py       # Aba de controle e monitoramento
│   ├── tab_accounts.py        # Aba de gerenciamento de contas
│   ├── tab_config.py          # Aba de configuração de jobs
│   ├── tab_history.py         # Aba de histórico
│   └── tab_advanced.py        # Aba de configurações avançadas
│
├── sessions/                  # Arquivos .session (não commite!)
├── logs/                      # Logs do sistema (gerado automaticamente)
└── mirrorclone.db             # Banco de dados SQLite (gerado automaticamente)
```

---

## 🔧 Arquitetura Técnica

### Bridge GUI ↔ Asyncio

O Telegram é assíncrono (asyncio), mas o Tkinter é síncrono e só funciona na thread principal. A solução:

```
Thread Principal (Tkinter/GUI)
    ↕ via queue.Queue
Thread Secundária (asyncio event loop)
    → Operações Telegram
    → Callbacks de progresso → queue → GUI thread → update widgets
```

### Fluxo de Clonagem

```
iter_messages(source, reverse=True, min_id=last_id)
    ↓
    is_eligible_media()? (foto ou vídeo/GIF)
        → NÃO: incrementa total_skipped, próxima
        → SIM: continua
    ↓
    Tem grouped_id? (album)
        → SIM: acumula no buffer, espera 2s
        → NÃO: send_file diretamente
    ↓
    anti_ban.safe_execute(send_file)
        → FloodWaitError? aguarda + retry
        → Outros erros? back-off exponencial
    ↓
    salva last_message_id no banco
    ↓
    anti_ban.smart_delay()
        → delay base ± random
        → pausa entre batches
        → verifica rate limit
```

---

## 🐛 Problemas Comuns

### "API_ID inválido"
- Verifique se copiou corretamente de my.telegram.org
- O API_ID deve ser apenas números

### "Sessão não autorizada"
- Delete o arquivo `.session` da conta e faça login novamente
- A sessão pode ter expirado se a conta foi inativa por muito tempo

### "ChannelPrivateError"
- Você precisa ser membro do canal origem para acessar as mensagens
- Entre no canal manualmente primeiro com a conta usada

### "FloodWaitError frequente"
- Aumente o delay base e a variação
- Use múltiplas contas
- Reduza o limite de mídias por hora

### Interface não abre no Linux
```bash
sudo apt install python3-tk  # Ubuntu/Debian
# ou
sudo dnf install python3-tkinter  # Fedora
```

---

## ⚠️ Aviso Legal

Este software é fornecido para fins educacionais e de backup pessoal.

- **Respeite os Termos de Serviço do Telegram**
- **Não clone conteúdo protegido por direitos autorais sem permissão**
- **O uso indevido é de única responsabilidade do usuário**
- O autor não se responsabiliza por bans ou consequências do uso

---

## 📄 Licença

MIT License — veja [LICENSE](LICENSE) para detalhes.
