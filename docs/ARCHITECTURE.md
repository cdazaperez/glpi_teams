# Arquitectura GLPI Teams Integration

## 1. Visión General

Esta solución integra Microsoft Teams con GLPI para permitir la gestión de tickets de soporte directamente desde Teams.

```
┌─────────────────────────────────────────────────────────────────────────┐
│                          MICROSOFT TEAMS                                │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐                  │
│  │   Usuarios   │  │   Agentes    │  │   Canales    │                  │
│  │   Finales    │  │   Técnicos   │  │   Soporte    │                  │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘                  │
└─────────┼─────────────────┼─────────────────┼───────────────────────────┘
          │                 │                 │
          └────────────────┬┴─────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                      AZURE BOT SERVICE                                  │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │  Bot Framework Adapter                                           │  │
│  │  - Autenticación con Azure AD                                    │  │
│  │  - Validación de tokens                                          │  │
│  │  - Enrutamiento de mensajes                                      │  │
│  └──────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────┬───────────────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                    BACKEND (FastAPI + Python)                           │
│  ┌────────────────┐  ┌────────────────┐  ┌────────────────┐            │
│  │  Bot Handler   │  │  REST API      │  │  Webhooks      │            │
│  │  /api/messages │  │  /api/tickets  │  │  /api/webhooks │            │
│  └───────┬────────┘  └───────┬────────┘  └───────┬────────┘            │
│          └───────────────────┼───────────────────┘                     │
│                              │                                          │
│  ┌───────────────────────────▼─────────────────────────────────────┐   │
│  │                    SERVICES LAYER                                │   │
│  │  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐           │   │
│  │  │ TicketService│  │ UserService  │  │RoutingService│           │   │
│  │  └──────────────┘  └──────────────┘  └──────────────┘           │   │
│  └────────────────────────────┬────────────────────────────────────┘   │
│                               │                                         │
│  ┌────────────────────────────▼────────────────────────────────────┐   │
│  │                    DATA LAYER                                    │   │
│  │  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐           │   │
│  │  │ GLPI Client  │  │  Database    │  │    Redis     │           │   │
│  │  │ (REST API)   │  │ (PostgreSQL) │  │   (Cache)    │           │   │
│  │  └──────────────┘  └──────────────┘  └──────────────┘           │   │
│  └─────────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────┘
          │                                            │
          ▼                                            ▼
┌─────────────────────┐                    ┌─────────────────────┐
│        GLPI         │                    │    n8n (Opcional)   │
│  ┌───────────────┐  │                    │  ┌───────────────┐  │
│  │ REST API      │  │                    │  │  Workflows    │  │
│  │ /apirest.php  │  │                    │  │  - Polling    │  │
│  └───────────────┘  │                    │  │  - Notif.     │  │
│  ┌───────────────┐  │                    │  └───────────────┘  │
│  │   Database    │  │                    └─────────────────────┘
│  │  (MariaDB)    │  │
│  └───────────────┘  │
└─────────────────────┘
```

## 2. Componentes Principales

### 2.1 Bot de Teams (Azure Bot Service)

**Responsabilidades:**
- Recibir y procesar mensajes de usuarios
- Renderizar Adaptive Cards
- Manejar submissions de formularios
- Enviar notificaciones proactivas

**Archivo clave:** `app/bot/teams_bot.py`

### 2.2 Backend FastAPI

**Endpoints principales:**

| Endpoint | Método | Descripción |
|----------|--------|-------------|
| `/api/messages` | POST | Webhook de Azure Bot Service |
| `/api/tickets` | GET/POST | CRUD de tickets |
| `/api/tickets/{id}/status` | PATCH | Cambiar estado |
| `/api/tickets/{id}/comments` | POST | Agregar comentarios |
| `/api/webhooks/glpi` | POST | Recibir eventos de GLPI |
| `/api/webhooks/n8n` | POST | Integración con n8n |
| `/api/admin/*` | GET/POST | Administración |

### 2.3 Cliente GLPI

**Endpoints de GLPI utilizados:**

| Endpoint | Operación |
|----------|-----------|
| `initSession` | Autenticación |
| `Ticket` | CRUD de tickets |
| `Ticket_User` | Asignaciones |
| `Group_Ticket` | Grupos asignados |
| `ITILFollowup` | Comentarios |
| `ITILSolution` | Soluciones |
| `ITILCategory` | Categorías |
| `User` | Usuarios |
| `Group` | Grupos |
| `search/Ticket` | Búsqueda |

### 2.4 Base de Datos Local

**Modelos:**

```
UserMapping
├── teams_user_id (PK)
├── glpi_user_id
├── conversation_reference
└── is_agent

RoutingRule
├── id (PK)
├── name
├── priority
├── conditions (JSON)
└── assign_to_group_id

TicketSync
├── glpi_ticket_id (PK)
├── status_cache
├── requester_teams_id
└── last_notification_sent

ActivityLog
├── id (PK)
├── action_type
├── actor_teams_id
└── glpi_ticket_id
```

## 3. Flujos de Datos

### 3.1 Creación de Ticket desde Teams

```
Usuario                Teams Bot              Backend              GLPI
   │                      │                     │                   │
   │  "crear ticket"      │                     │                   │
   │─────────────────────>│                     │                   │
   │                      │  POST /api/messages │                   │
   │                      │────────────────────>│                   │
   │                      │                     │ GET categories    │
   │                      │                     │──────────────────>│
   │                      │                     │<──────────────────│
   │  [Adaptive Card      │<────────────────────│                   │
   │   Form]              │                     │                   │
   │<─────────────────────│                     │                   │
   │                      │                     │                   │
   │  [Submit Form]       │                     │                   │
   │─────────────────────>│                     │                   │
   │                      │  POST /api/messages │                   │
   │                      │  (card submission)  │                   │
   │                      │────────────────────>│                   │
   │                      │                     │ Apply routing     │
   │                      │                     │ rules             │
   │                      │                     │                   │
   │                      │                     │ POST Ticket       │
   │                      │                     │──────────────────>│
   │                      │                     │<──────────────────│
   │                      │                     │ Store sync        │
   │                      │                     │                   │
   │  [Confirmation       │<────────────────────│                   │
   │   Card]              │                     │                   │
   │<─────────────────────│                     │                   │
```

### 3.2 Notificación de Cambios en GLPI

```
GLPI               n8n/Polling           Backend              Teams
  │                    │                    │                   │
  │  [Ticket updated]  │                    │                   │
  │                    │                    │                   │
  │<───────────────────│  Poll changes      │                   │
  │                    │  every 60s         │                   │
  │────────────────────>                    │                   │
  │                    │ POST /webhooks/n8n │                   │
  │                    │───────────────────>│                   │
  │                    │                    │ Get user mapping  │
  │                    │                    │ Get conv. ref     │
  │                    │                    │                   │
  │                    │                    │ Proactive message │
  │                    │                    │──────────────────>│
  │                    │                    │                   │
  │                    │                    │                   │ [Notification]
  │                    │                    │                   │────────────>
```

## 4. Seguridad

### 4.1 Autenticación

```
┌─────────────────────────────────────────────────────────────┐
│                    FLUJO DE AUTENTICACIÓN                    │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  Teams → Bot Service                                         │
│  ────────────────────                                        │
│  • Azure AD OAuth 2.0                                        │
│  • Token JWT validado por Bot Framework                      │
│  • App ID + Secret                                           │
│                                                              │
│  Backend → GLPI                                              │
│  ──────────────────                                          │
│  • App Token (header)                                        │
│  • User Token o Session Token                                │
│  • Sesiones con timeout                                      │
│                                                              │
│  Webhooks                                                    │
│  ────────                                                    │
│  • X-Webhook-Token header                                    │
│  • Verificación de origen                                    │
│                                                              │
└─────────────────────────────────────────────────────────────┘
```

### 4.2 Gestión de Secretos

| Secreto | Almacenamiento | Uso |
|---------|----------------|-----|
| MICROSOFT_APP_PASSWORD | Azure Key Vault | Bot auth |
| GLPI_APP_TOKEN | Environment | GLPI API |
| GLPI_USER_TOKEN | Environment | GLPI API |
| SECRET_KEY | Environment | JWT signing |
| DB_PASSWORD | Environment | Database |

## 5. Escalabilidad

### 5.1 Horizontal Scaling

```
                    Load Balancer
                         │
           ┌─────────────┼─────────────┐
           │             │             │
           ▼             ▼             ▼
      ┌─────────┐   ┌─────────┐   ┌─────────┐
      │ API 1   │   │ API 2   │   │ API 3   │
      └────┬────┘   └────┬────┘   └────┬────┘
           │             │             │
           └─────────────┼─────────────┘
                         │
              ┌──────────┴──────────┐
              │                     │
              ▼                     ▼
         ┌─────────┐          ┌─────────┐
         │PostgreSQL│         │  Redis  │
         │(Primary) │         │ Cluster │
         └─────────┘          └─────────┘
```

### 5.2 Consideraciones

- **Stateless API:** Cada instancia es independiente
- **Session storage:** Redis para conversation references
- **Database:** PostgreSQL con connection pooling
- **Polling:** Solo una instancia (usar Redis locks)

## 6. Monitoreo

### 6.1 Métricas Clave

- Tickets creados por hora
- Tiempo de respuesta del bot
- Errores de GLPI API
- Notificaciones enviadas
- Latencia de endpoints

### 6.2 Logging

```python
# Structured logging con contexto
{
    "timestamp": "2024-01-15T10:30:00Z",
    "level": "INFO",
    "app": "glpi-teams",
    "action": "ticket_created",
    "ticket_id": 12345,
    "teams_user": "user@company.com",
    "duration_ms": 150
}
```

## 7. Recuperación de Errores

### 7.1 Retry Policy

```python
# Configuración de reintentos
GLPI_RETRY_ATTEMPTS = 3
GLPI_RETRY_DELAY = 2  # segundos
GLPI_RETRY_BACKOFF = 2  # exponential
```

### 7.2 Circuit Breaker

- Falla después de 5 errores consecutivos
- Tiempo de recuperación: 60 segundos
- Notifica al canal de soporte

## 8. Integración con n8n

### 8.1 Workflows Disponibles

| Workflow | Trigger | Acción |
|----------|---------|--------|
| GLPI Polling | Schedule (5min) | Detectar cambios |
| Notification Sender | Webhook | Enviar Teams msg |
| Daily Report | Schedule (daily) | Resumen de tickets |
| SLA Monitor | Schedule (hourly) | Alertas de SLA |

### 8.2 Comunicación

```
n8n → Backend
─────────────
POST /api/webhooks/n8n
{
    "action": "send_notification",
    "ticket_id": 123,
    "data": {...}
}

Backend → n8n
─────────────
POST http://n8n:5678/webhook/glpi-event
{
    "event_type": "ticket_created",
    "ticket": {...}
}
```
