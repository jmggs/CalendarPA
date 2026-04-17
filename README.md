# 🔔 CalendarPA Alert

Monitoriza o Google Calendar e dispara sons no computador ligado a um sistema de PA (Public Address).  
Interface gráfica com painel de controlo remoto via HTTP.

<img width="329" height="245" alt="image" src="https://github.com/user-attachments/assets/aaa2baad-a4a6-4cd2-addc-8e638c9dfa5a" />

## Compatibilidade

| Sistema | Suportado |
|---------|-----------|
| Windows | ✅ |
| macOS   | ✅ |
| Linux   | ✅ |

## Funcionalidades

- Monitoriza o Google Calendar em tempo real
- Dispara um ficheiro WAV antes de cada evento (ex: 10, 5 e 1 minuto antes)
- Interface gráfica (sem consola)
- API HTTP remota para disparar o som manualmente
- Página web de gestão acessível na rede local
- Configuração editável pela interface — sem tocar em ficheiros

## Instalação

### 1. Python 3.8+

Certifique-se que tem Python instalado:
```bash
python3 --version
```

### 2. Dependências

```bash
pip install -r requirements.txt
```

### 3. Credenciais Google Calendar

1. Aceda a [console.cloud.google.com](https://console.cloud.google.com)
2. Crie um projeto e ative a **Google Calendar API**
3. Crie credenciais → **OAuth 2.0** → Desktop App
4. Descarregue o JSON e guarde como `credentials_google.json` na pasta do projeto
5. Na primeira execução abrirá o browser para autorizar

### 4. Executar

```bash
python calendar_pa_gui.py
```

## Compilar em executável

### Windows
```bat
INSTALAR_WINDOWS.bat
```

### macOS / Linux
```bash
pip install pyinstaller
pyinstaller --onefile --noconsole --name CalendarPA_Alert calendar_pa_gui.py
```

## Remote API

Por defeito arranca em `http://0.0.0.0:8765`. Acessível em qualquer dispositivo na rede.

| Método | Endpoint | Descrição |
|--------|----------|-----------|
| GET | `/remote` | Página web de gestão |
| GET | `/api/status` | Estado e próximos eventos (JSON) |
| POST | `/api/trigger` | Dispara o som manualmente |
| POST | `/api/start` | Inicia o monitor |
| POST | `/api/stop` | Para o monitor |

Exemplo:
```bash
curl -X POST http://192.168.1.10:8765/api/trigger
```

## Configuração (`config.json`)

| Campo | Descrição | Default |
|-------|-----------|---------|
| `provider` | `"google"` ou `"outlook"` | `"google"` |
| `alert_minutes_before` | Lista de minutos de antecedência | `[10, 5, 1]` |
| `sound_file` | Caminho para o WAV | `"alert.wav"` |
| `volume` | Volume 0–100 | `100` |
| `repeat_sound` | Repetições do som | `3` |
| `poll_interval_seconds` | Frequência de verificação | `30` |
| `calendar_ids` | IDs dos calendários Google | `["primary"]` |
| `remote_port` | Porta HTTP da API remota | `8765` |
| `remote_enabled` | Ativar API remota | `true` |

## Ficheiros necessários

```
📁 calendarpa/
├── calendar_pa_gui.py        ← programa principal
├── config.json               ← configuração (gerada automaticamente)
├── alert.wav                 ← som (gerado automaticamente se não existir)
├── credentials_google.json   ← credenciais Google (você fornece)
├── token_google.json         ← token OAuth (gerado na 1ª execução)
├── requirements.txt
└── README.md
```

## Arranque automático

### Windows
```bat
INSTALAR_WINDOWS.bat
```
Adiciona ao registo `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`.

### macOS (launchd)
```bash
cp com.calendarpa.plist ~/Library/LaunchAgents/
launchctl load ~/Library/LaunchAgents/com.calendarpa.plist
```

### Linux (systemd)
```bash
sudo cp calendarpa.service /etc/systemd/system/
sudo systemctl enable calendarpa
sudo systemctl start calendarpa
```

## Licença

MIT
