# GLPI Queue Notification Monitor & Auto-Healer 🚑⚙️

Um script Python robusto para monitorar, alertar e corrigir automaticamente (Self-Healing) travamentos na fila de notificações (`queuednotification`) do sistema de chamados GLPI.

## ⚠️ A Motivação (O Problema do GLPI)
Quem administra o GLPI em ambientes de produção sabe que a tarefa agendada responsável por enviar e-mails (`queuednotification`) pode, ocasionalmente, travar. 

Isso geralmente ocorre devido a picos de processamento, falhas temporárias de rede com o servidor SMTP ou timeouts do PHP. Quando isso acontece:
1. A tarefa fica com o status travado em **"Executando"** (`state = 2`).
2. O sistema de segurança do próprio GLPI pode acabar mudando o status da tarefa para **"Desabilitado"** (`state = 0`).
3. **Resultado:** A fila de e-mails acumula silenciosamente, os usuários param de receber atualizações de chamados e a equipe de TI só descobre o problema quando começam as reclamações.

## 💡 A Solução (Como o script atua)
Este script atua como um "Cão de Guarda" (Watchdog) externo, conectando-se diretamente ao banco de dados do GLPI para verificar a saúde da tarefa. Ele possui uma inteligência de **Rechecagem (Smart Check)** que evita falsos positivos.

**O Ciclo de Autocura:**
1. **Detecção:** Identifica se a tarefa está travada há mais de 60 segundos (sem progresso no `date_mod`) ou se foi desabilitada.
2. **Alerta:** Envia uma notificação imediata para um Canal ou Grupo do Telegram.
3. **Vazão Total (Flush):** Altera temporariamente o limite de envio da fila para `999` e-mails, abrindo a "porteira" para limpar o acúmulo.
4. **Destravamento (Self-Healing):** Executa comandos CLI (`task:unlock` e `cron.php --force`) para forçar o GLPI a enviar os e-mails na mesma hora.
5. **Normalização:** Aguarda o processamento, restaura o limite de segurança para `10` e-mails por ciclo e avisa no Telegram que o sistema voltou ao normal.

---

## 🚀 Pré-requisitos

* Python 3.x instalado no servidor.
* Bibliotecas Python: `pymysql` e `requests`.
```bash
  pip install pymysql requests

```

* Acesso ao banco de dados do GLPI (MySQL/MariaDB).
* Um Bot do Telegram configurado e adicionado como Administrador no seu canal/grupo.

---

## ⚙️ Configuração

Abra o arquivo `monitor_glpi.py` e edite o bloco de configurações no topo do arquivo:

```python
# --- CONFIGURAÇÕES DE BANCO DE DADOS ---
DB_HOST = '127.0.0.1'
DB_PORT = 3306 # Mude se usar porta customizada (ex: 3309 via Docker)
DB_USER = 'seu_usuario_glpi'
DB_PASS = 'sua_senha'
DB_NAME = 'nome_do_banco'

# --- CONFIGURAÇÕES DO TELEGRAM ---
TELEGRAM_TOKEN = 'SEU_TOKEN_DO_BOT_AQUI'
# Dica: IDs de Canais privados sempre começam com -100
TELEGRAM_CHAT_IDS = ['SEU_ID_1', '-1001234567890'] 

# --- CONFIGURAÇÕES DE COMPORTAMENTO ---
TIMEOUT_SECONDS = 60 # Tempo de tolerância para considerar travado
CHECK_INTERVAL = 15  # Frequência de verificação do script

```

---

## 🔧 Alternativas de Execução (Docker vs Host)

Dependendo de como a sua infraestrutura está montada, a forma de forçar o GLPI a rodar comandos via CLI muda. O script pode ser facilmente adaptado para o seu cenário alterando a parte final do bloco de Autocura.

### Cenário A: GLPI rodando em Docker (Alpine/Nginx/Apache)

Se o seu GLPI roda em um contêiner, o script precisa usar o `docker exec` para injetar o comando lá dentro.
*Edite as variáveis no script de acordo com seu ambiente:*

```python
DOCKER_CONTAINER = 'glpi-novo'
GLPI_DIR_CONTAINER = '/var/www/localhost/htdocs'
PHP_CMD = 'php81' # ou apenas 'php'

# Comandos utilizados no script:
cmd_unlock = f"/usr/bin/docker exec {DOCKER_CONTAINER} {PHP_CMD} {GLPI_DIR_CONTAINER}/bin/console glpi:task:unlock queuednotification"
cmd_cron = f"/usr/bin/docker exec {DOCKER_CONTAINER} {PHP_CMD} {GLPI_DIR_CONTAINER}/front/cron.php --force queuednotification"
```

### Cenário B: GLPI rodando direto no Host (ex: Debian/Ubuntu clássico)

Se o GLPI está instalado fisicamente no servidor (geralmente em `/var/www/html/glpi`), você não usará o Docker. Substitua as linhas de execução (`subprocess.run`) no bloco de autocura para rodar com o usuário do servidor web (ex: `www-data`):

```python
GLPI_DIR = '/var/www/html/glpi'

# Comandos para host local (substitua os comandos docker do script por estes):
cmd_unlock = f"sudo -u www-data php {GLPI_DIR}/bin/console glpi:task:unlock queuednotification"
cmd_cron = f"sudo -u www-data php {GLPI_DIR}/front/cron.php --force queuednotification"
```
---
## Daemonizando no Linux (Systemd)

Para garantir que o script rode continuamente em background e inicie junto com o sistema (ideal para distribuições como Debian e Ubuntu), crie um serviço no systemd.

1. Crie o arquivo de serviço:
```bash
sudo nano /etc/systemd/system/glpi-monitor.service
```
2. Cole a configuração abaixo (ajuste os caminhos conforme sua instalação):
```ini
[Unit]
Description=Monitor e Auto-Healing da Fila de Notificacao do GLPI
After=network.target mysql.service docker.service

[Service]
Type=simple
User=root
# O parâmetro -u força o Python a gravar os logs em tempo real
ExecStart=/usr/bin/python3 -u /opt/scripts/monitor_glpi.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```
3. Ative e inicie o serviço:
```bash
sudo systemctl daemon-reload
sudo systemctl enable glpi-monitor
sudo systemctl start glpi-monitor

```
4. Acompanhe os logs em tempo real:
```bash
sudo journalctl -u glpi-monitor -f
```
---
**Nota sobre o parâmetro de limite:** O script restaura a quantidade de e-mails enviados por vez para `10` após aplicar a vazão total (`param = 10`). Se o seu GLPI está configurado nativamente com outro valor, ajuste essa linha no código para refletir o padrão da sua organização.
