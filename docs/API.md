# API Reference

## Base URL

```
Production: https://tu-dominio.com/api
Development: http://localhost:8000/api
```

## Autenticación

Las llamadas a la API requieren autenticación mediante header:

```http
X-Webhook-Token: your-webhook-token
```

Para endpoints de bot, Azure Bot Service maneja la autenticación automáticamente.

---

## Endpoints

### Health Check

#### GET /health

Verifica el estado del servicio.

**Response:**
```json
{
  "status": "healthy",
  "version": "1.0.0",
  "glpi_connected": true,
  "database_connected": true,
  "redis_connected": true,
  "bot_registered": true
}
```

---

### Tickets

#### POST /api/tickets

Crear un nuevo ticket.

**Query Parameters:**
| Param | Type | Required | Description |
|-------|------|----------|-------------|
| teams_user_id | string | Yes | Teams user ID |

**Request Body:**
```json
{
  "name": "No puedo acceder al sistema",
  "content": "Desde ayer no puedo entrar al ERP...",
  "itilcategories_id": 5,
  "urgency": 3,
  "type": 1
}
```

**Response:**
```json
{
  "success": true,
  "message": "Ticket created successfully",
  "data": {
    "id": 12345,
    "name": "No puedo acceder al sistema",
    "status": 1,
    "status_name": "New",
    "assigned_user": "Juan Perez",
    "assigned_group": "Soporte N1"
  }
}
```

---

#### GET /api/tickets/{ticket_id}

Obtener detalles de un ticket.

**Path Parameters:**
| Param | Type | Description |
|-------|------|-------------|
| ticket_id | int | GLPI Ticket ID |

**Response:**
```json
{
  "success": true,
  "data": {
    "id": 12345,
    "name": "No puedo acceder al sistema",
    "content": "Desde ayer no puedo entrar...",
    "status": 2,
    "status_name": "Processing (assigned)",
    "priority": 3,
    "priority_name": "Medium",
    "urgency": 3,
    "urgency_name": "Medium",
    "type": 1,
    "type_name": "Incident",
    "category_id": 5,
    "category_name": "Software > ERP",
    "date_creation": "2024-01-15T10:30:00Z",
    "date_mod": "2024-01-15T11:45:00Z",
    "requesters": [
      {"id": 10, "name": "Maria Garcia", "type": "requester"}
    ],
    "assigned_users": [
      {"id": 5, "name": "Juan Perez", "type": "assigned"}
    ],
    "assigned_groups": [
      {"id": 2, "name": "Soporte N1", "type": "assigned"}
    ]
  }
}
```

---

#### GET /api/tickets

Listar tickets de un usuario.

**Query Parameters:**
| Param | Type | Required | Default | Description |
|-------|------|----------|---------|-------------|
| teams_user_id | string | Yes | - | Teams user ID |
| status | int[] | No | Not closed | Filter by status |
| page | int | No | 1 | Page number |
| page_size | int | No | 20 | Items per page |

**Response:**
```json
{
  "success": true,
  "data": [
    {
      "id": 12345,
      "name": "No puedo acceder al sistema",
      "status": 2,
      "status_name": "Processing",
      "priority": 3,
      "priority_name": "Medium",
      "date_creation": "2024-01-15T10:30:00Z",
      "date_mod": "2024-01-15T11:45:00Z",
      "category_name": "Software > ERP",
      "requester_name": "Maria Garcia",
      "assigned_name": "Juan Perez"
    }
  ]
}
```

---

#### PATCH /api/tickets/{ticket_id}/status

Cambiar estado de un ticket.

**Query Parameters:**
| Param | Type | Required |
|-------|------|----------|
| teams_user_id | string | Yes |

**Request Body:**
```json
{
  "ticket_id": 12345,
  "new_status": 5,
  "comment": "Problema resuelto reiniciando el servicio",
  "solution": "Se reinició el servicio de autenticación..."
}
```

**Status Codes:**
| Code | Name |
|------|------|
| 1 | New |
| 2 | Processing (assigned) |
| 3 | Processing (planned) |
| 4 | Pending |
| 5 | Solved |
| 6 | Closed |

---

#### POST /api/tickets/{ticket_id}/comments

Agregar comentario a un ticket.

**Request Body:**
```json
{
  "ticket_id": 12345,
  "content": "Usuario confirma que el problema persiste",
  "is_private": false
}
```

---

#### GET /api/tickets/{ticket_id}/history

Obtener historial de seguimientos.

**Query Parameters:**
| Param | Type | Default |
|-------|------|---------|
| limit | int | 20 |

**Response:**
```json
{
  "success": true,
  "data": [
    {
      "id": 456,
      "content": "Se reinició el servicio",
      "date": "2024-01-15T11:30:00Z",
      "user_id": 5,
      "is_private": false
    }
  ]
}
```

---

### Agent Endpoints

#### GET /api/tickets/agent/assigned

Listar tickets asignados a un agente.

**Query Parameters:**
| Param | Type | Required |
|-------|------|----------|
| teams_user_id | string | Yes |
| status | int[] | No |
| page | int | No |
| page_size | int | No |

---

### Webhooks

#### POST /api/webhooks/glpi

Recibir eventos de GLPI.

**Request Body:**
```json
{
  "event_type": "ticket_updated",
  "timestamp": "2024-01-15T12:00:00Z",
  "source": "glpi",
  "data": {
    "ticket_id": 12345,
    "title": "No puedo acceder al sistema",
    "update_type": "status",
    "new_value": "Solved",
    "requester_teams_id": "user123",
    "assigned_teams_id": "agent456"
  }
}
```

**Event Types:**
- `ticket_created`
- `ticket_updated`
- `ticket_closed`
- `followup_added`

---

#### POST /api/webhooks/n8n

Recibir acciones de n8n.

**Request Body:**
```json
{
  "action": "send_notification",
  "ticket_id": 12345,
  "data": {
    "title": "No puedo acceder al sistema",
    "type": "status",
    "value": "Solved",
    "requester_teams_id": "user123"
  },
  "metadata": {}
}
```

**Actions:**
- `send_notification`: Enviar notificación a Teams
- `sync_ticket`: Sincronizar ticket desde GLPI
- `refresh_categories`: Actualizar caché de categorías

---

### Admin Endpoints

#### GET /api/admin/users

Listar mapeos de usuarios.

**Query Parameters:**
| Param | Type | Description |
|-------|------|-------------|
| is_agent | bool | Filter by agent status |

---

#### POST /api/admin/users

Crear mapeo de usuario manual.

**Request Body:**
```json
{
  "teams_user_id": "user123",
  "teams_tenant_id": "tenant456",
  "teams_user_email": "user@company.com",
  "teams_display_name": "John Doe",
  "glpi_user_id": 10,
  "glpi_username": "jdoe",
  "is_agent": false
}
```

---

#### GET /api/admin/rules

Listar reglas de enrutamiento.

---

#### POST /api/admin/rules

Crear regla de enrutamiento.

**Request Body:**
```json
{
  "name": "VIP Support",
  "priority": 10,
  "description": "High priority for VIP users",
  "conditions": {
    "keywords": ["[VIP]", "[URGENTE]"],
    "priority": {"gte": 4}
  },
  "assign_to_group_id": 2,
  "set_priority": 5
}
```

---

#### GET /api/admin/catalog/categories

Obtener categorías de GLPI.

---

#### GET /api/admin/catalog/groups

Obtener grupos de GLPI.

**Query Parameters:**
| Param | Type | Default | Description |
|-------|------|---------|-------------|
| tech_only | bool | false | Only technician groups |

---

#### GET /api/admin/status

Estado del sistema.

**Response:**
```json
{
  "status": "healthy",
  "glpi_connection": "connected",
  "synced_tickets": 1523,
  "total_activities": 8934
}
```

---

## Error Responses

```json
{
  "success": false,
  "message": "Error description",
  "errors": ["Detailed error 1", "Detailed error 2"]
}
```

**HTTP Status Codes:**
| Code | Description |
|------|-------------|
| 200 | Success |
| 400 | Bad Request |
| 401 | Unauthorized |
| 404 | Not Found |
| 500 | Server Error |
