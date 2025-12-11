# GLPI Teams Integration

Integración completa entre Microsoft Teams y GLPI para gestión de tickets de soporte.

## Características

- **Usuarios finales** pueden desde Teams:
  - Crear tickets de soporte con formularios interactivos
  - Ver sus tickets abiertos
  - Consultar estado de tickets específicos
  - Recibir notificaciones de actualizaciones

- **Agentes/Técnicos** pueden desde Teams:
  - Ver tickets asignados
  - Cambiar estados de tickets
  - Agregar comentarios y documentación
  - Cerrar tickets con solución

- **Asignación automática** basada en:
  - Categoría del servicio
  - Palabras clave
  - Prioridad/urgencia
  - Reglas personalizables

## Arquitectura

```
Teams ←→ Azure Bot Service ←→ FastAPI Backend ←→ GLPI
                                    ↓
                               PostgreSQL
                                    ↓
                              n8n (opcional)
```

## Stack Tecnológico

- **Backend**: Python 3.11 + FastAPI
- **Bot**: Azure Bot Service + Bot Framework
- **Database**: PostgreSQL 15
- **Cache**: Redis 7
- **Orquestación**: Docker Compose
- **Opcional**: n8n para workflows adicionales

## Quick Start

### 1. Clonar y configurar

```bash
git clone https://github.com/tu-org/glpi-teams.git
cd glpi-teams
cp .env.example .env
# Editar .env con tus credenciales
```

### 2. Iniciar servicios

```bash
docker-compose up -d
```

### 3. Verificar

```bash
curl http://localhost:8000/health
```

## Configuración Requerida

### Azure

1. App Registration en Azure AD
2. Azure Bot Service configurado
3. Canal de Teams habilitado

### GLPI

1. API REST habilitada
2. App Token generado
3. User Token para el bot

### Variables de Entorno

```env
# GLPI
GLPI_URL=https://tu-glpi.com
GLPI_APP_TOKEN=xxx
GLPI_USER_TOKEN=xxx

# Azure
MICROSOFT_APP_ID=xxx
MICROSOFT_APP_PASSWORD=xxx
MICROSOFT_TENANT_ID=xxx

# Database
DATABASE_URL=postgresql+asyncpg://user:pass@db:5432/glpi_teams
```

## Documentación

- [Arquitectura](docs/ARCHITECTURE.md)
- [Guía de Despliegue](docs/DEPLOYMENT.md)
- [API Reference](docs/API.md)

## Estructura del Proyecto

```
glpi-teams/
├── app/
│   ├── api/           # Endpoints FastAPI
│   ├── bot/           # Bot de Teams
│   ├── cards/         # Adaptive Cards
│   ├── glpi/          # Cliente GLPI
│   ├── models/        # Modelos SQLAlchemy
│   ├── notifications/ # Sistema de notificaciones
│   ├── schemas/       # Schemas Pydantic
│   ├── services/      # Lógica de negocio
│   └── main.py        # Entrada de la aplicación
├── config/
│   ├── routing_rules.yaml
│   └── teams_manifest/
├── docs/
├── n8n_flows/
├── docker-compose.yml
└── requirements.txt
```

## Comandos del Bot

| Comando | Descripción |
|---------|-------------|
| `crear ticket` | Abrir formulario de creación |
| `mis tickets` | Ver tickets abiertos |
| `ticket #123` | Ver ticket específico |
| `dashboard` | Panel de agente |
| `ayuda` | Mostrar ayuda |

## Desarrollo

### Ejecutar localmente

```bash
# Crear entorno virtual
python -m venv venv
source venv/bin/activate  # Linux/Mac
# o: venv\Scripts\activate  # Windows

# Instalar dependencias
pip install -r requirements.txt

# Ejecutar
uvicorn app.main:app --reload
```

### Tests

```bash
pytest tests/ -v
```

### Migraciones

```bash
# Crear migración
alembic revision --autogenerate -m "descripcion"

# Aplicar migraciones
alembic upgrade head
```

## Licencia

MIT License
