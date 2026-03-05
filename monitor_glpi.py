import time
import pymysql
import requests
import subprocess

# --- CONFIGURAÇÕES DE BANCO DE DADOS ---
DB_HOST = '127.0.0.1'
DB_PORT = 3306
DB_USER = 'seu_usuario_glpi'
DB_PASS = 'sua_senha'
DB_NAME = 'nome_do_banco'

# --- CONFIGURAÇÕES DO TELEGRAM ---
TELEGRAM_TOKEN = 'SEU_TOKEN_DO_BOT_AQUI'
TELEGRAM_CHAT_IDS = ['SEU_ID_1', '-1001234567890'] 

DOCKER_CONTAINER = 'glpi-novo'
GLPI_DIR_CONTAINER = '/var/www/localhost/htdocs'
PHP_CMD = 'php81'

# Aumentado para 60 segundos para maior tranquilidade
TIMEOUT_SECONDS = 60 
CHECK_INTERVAL = 15
# ---------------------

def enviar_telegram(mensagem):
    for chat_id in TELEGRAM_CHAT_IDS:
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        payload = {'chat_id': chat_id, 'text': mensagem}
        try:
            requests.post(url, data=payload, timeout=5)
        except Exception as e:
            print(f"[TELEGRAM] Erro: {e}")

def monitorar():
    alerta_enviado = False
    ultima_data_mod = None 
    
    print(f"Monitoramento inteligente ativo (Timeout: {TIMEOUT_SECONDS}s)...")
    
    while True:
        try:
            conn = pymysql.connect(
                host=DB_HOST, port=DB_PORT, user=DB_USER,
                password=DB_PASS, database=DB_NAME,
                cursorclass=pymysql.cursors.DictCursor
            )
            
            with conn.cursor() as cursor:
                query = """
                SELECT state, date_mod,
                       TIMESTAMPDIFF(SECOND, date_mod, NOW()) AS diferenca_segundos 
                FROM glpi_crontasks 
                WHERE name = 'queuednotification'
                """
                cursor.execute(query)
                tarefa = cursor.fetchone()

                if tarefa:
                    estado = tarefa['state']
                    diferenca = tarefa['diferenca_segundos']
                    data_atual_mod = tarefa['date_mod']
                    
                    # Travada se: Running (2) + Diferença > 60s + Data_mod estática
                    travada = (estado == 2 and diferenca > TIMEOUT_SECONDS and data_atual_mod == ultima_data_mod)
                    desabilitada = (estado == 0) # state 0 conforme o dump enviado
                    
                    if (travada or desabilitada) and not alerta_enviado:
                        status_txt = "TRAVADA (Sem progresso)" if travada else "DESABILITADA"
                        print(f"[ALERTA] {status_txt}. Iniciando Autocura...")
                        enviar_telegram(f"🚨 Alerta TI: Fila {status_txt}! Iniciando recuperação com vazão total...")
                        alerta_enviado = True
                        
                        try:
                            # 1. Vazão Total e Reset de Estado
                            cursor.execute("UPDATE glpi_crontasks SET state = 1, lastrun = NULL, param = 999 WHERE name = 'queuednotification'")
                            conn.commit()
                            
                            # 2. Comandos no Docker
                            subprocess.run(f"/usr/bin/docker exec {DOCKER_CONTAINER} {PHP_CMD} {GLPI_DIR_CONTAINER}/bin/console glpi:task:unlock queuednotification", shell=True, capture_output=True)
                            subprocess.run(f"/usr/bin/docker exec {DOCKER_CONTAINER} {PHP_CMD} {GLPI_DIR_CONTAINER}/front/cron.php --force queuednotification", shell=True, capture_output=True)
                            
                            time.sleep(20) # Tempo extra para processar a fila grande
                            
                            # 3. Restaura limite para 10 conforme sua preferência
                            cursor.execute("UPDATE glpi_crontasks SET param = 10 WHERE name = 'queuednotification'")
                            conn.commit()
                            print("[AUTOCURA] Concluída com sucesso.")

                        except Exception as db_err:
                            print(f"[ERRO DB] {db_err}")
                    
                    elif estado == 1 and alerta_enviado:
                        print("[NORMALIZADO] Fila operando corretamente.")
                        enviar_telegram("✅ GLPI: Fila normalizada e limite restaurado.")
                        alerta_enviado = False
                    
                    ultima_data_mod = data_atual_mod

        except Exception as e:
            print(f"Erro: {e}")
        finally:
            if 'conn' in locals() and conn.open: conn.close()
        
        time.sleep(CHECK_INTERVAL)

if __name__ == '__main__':
    monitorar()
