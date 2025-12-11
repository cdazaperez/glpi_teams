# Guía de Despliegue

## 1. Requisitos Previos

### 1.1 Infraestructura

- **Azure Subscription** con permisos para crear:
  - Azure Bot Service
  - App Registration (Azure AD)

- **Servidor/Cloud** para el backend:
  - Docker y Docker Compose
  - O: Python 3.11+, PostgreSQL 15+, Redis 7+

- **GLPI** versión 9.5+ con:
  - API REST habilitada
  - App Token configurado
  - User Token para el bot

### 1.2 Accesos Necesarios

| Sistema | Acceso Requerido |
|---------|-----------------|
| Azure Portal | Contributor |
| GLPI | Super-Admin (para config) |
| DNS | Crear registros A/CNAME |
| SSL | Certificados válidos |

## 2. Configuración de Azure

### 2.1 Crear App Registration

1. Ir a Azure Portal → Azure Active Directory → App Registrations
2. New Registration:
   - Name: `GLPI Teams Bot`
   - Supported account types: `Single tenant`
3. Guardar:
   - Application (client) ID → `MICROSOFT_APP_ID`
   - Directory (tenant) ID → `MICROSOFT_TENANT_ID`
4. Certificates & Secrets → New client secret:
   - Guardar el valor → `MICROSOFT_APP_PASSWORD`

### 2.2 Crear Azure Bot Service

1. Ir a Azure Portal → Create Resource → Azure Bot
2. Configuración:
   ```
   Bot handle: glpi-support-bot
   Subscription: [tu suscripción]
   Resource Group: [crear o seleccionar]
   Pricing tier: Standard
   Microsoft App ID: [usar el creado arriba]
   ```
3. Configuration → Messaging endpoint:
   ```
   https://tu-dominio.com/api/messages
   ```
4. Channels → Add Microsoft Teams channel

### 2.3 Permisos de Graph API (Opcional)

Si necesitas notificaciones proactivas avanzadas:

1. App Registration → API Permissions
2. Add permission → Microsoft Graph:
   - `User.Read`
   - `ChatMessage.Send` (requires admin consent)

## 3. Configuración de GLPI

### 3.1 Habilitar API REST

1. Configuración → General → API
2. Activar: `Habilitar API REST`
3. Guardar

### 3.2 Crear App Token

1. Configuración → General → API → Tokens de aplicación
2. Agregar token de API:
   - Nombre: `Teams Integration`
   - Regenerar: No
3. Guardar y copiar el token → `GLPI_APP_TOKEN`

### 3.3 Crear User Token

1. Crear usuario de servicio en GLPI:
   - Usuario: `teams_bot`
   - Perfil: Self-Service + puede ver tickets de grupo
2. Preferencias del usuario → Tokens de API
3. Regenerar → Copiar token → `GLPI_USER_TOKEN`

## 4. Despliegue con Docker

### 4.1 Clonar y Configurar

```bash
# Clonar repositorio
git clone https://github.com/tu-org/glpi-teams.git
cd glpi-teams

# Crear archivo de configuración
cp .env.example .env

# Editar configuración
nano .env
```

### 4.2 Configurar .env

```env
# Application
APP_ENV=production
DEBUG=false

# GLPI
GLPI_URL=https://tu-glpi.com
GLPI_APP_TOKEN=tu_app_token_aqui
GLPI_USER_TOKEN=tu_user_token_aqui

# Azure Bot
MICROSOFT_APP_ID=tu_app_id
MICROSOFT_APP_PASSWORD=tu_app_password
MICROSOFT_TENANT_ID=tu_tenant_id

# Database
DATABASE_URL=postgresql+asyncpg://user:pass@db:5432/glpi_teams

# Security
SECRET_KEY=genera_una_clave_segura_aqui
```

### 4.3 Iniciar Servicios

```bash
# Desarrollo
docker-compose up -d

# Producción
docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d
```

### 4.4 Verificar Despliegue

```bash
# Ver logs
docker-compose logs -f api

# Verificar health
curl https://tu-dominio.com/health

# Verificar API
curl https://tu-dominio.com/docs
```

## 5. Configuración de DNS y SSL

### 5.1 DNS

Crear registro A o CNAME apuntando a tu servidor:
```
bot.tuempresa.com → IP_DEL_SERVIDOR
```

### 5.2 SSL con Let's Encrypt

```bash
# Instalar certbot
apt install certbot python3-certbot-nginx

# Obtener certificado
certbot --nginx -d bot.tuempresa.com

# Auto-renovación
certbot renew --dry-run
```

### 5.3 Nginx Configuration

```nginx
# /etc/nginx/sites-available/glpi-teams
server {
    listen 443 ssl http2;
    server_name bot.tuempresa.com;

    ssl_certificate /etc/letsencrypt/live/bot.tuempresa.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/bot.tuempresa.com/privkey.pem;

    location / {
        proxy_pass http://localhost:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_cache_bypass $http_upgrade;
    }
}

server {
    listen 80;
    server_name bot.tuempresa.com;
    return 301 https://$server_name$request_uri;
}
```

## 6. Publicar Bot en Teams

### 6.1 Preparar Manifest

1. Editar `config/teams_manifest/manifest.json`:
   - Reemplazar `{{MICROSOFT_APP_ID}}`
   - Reemplazar `{{BOT_DOMAIN}}`

2. Crear iconos:
   - `color.png`: 192x192 px
   - `outline.png`: 32x32 px (transparente)

3. Crear paquete ZIP:
```bash
cd config/teams_manifest
zip -r ../glpi-support-bot.zip *
```

### 6.2 Subir a Teams

**Para toda la organización (requiere admin):**

1. Teams Admin Center → Manage apps
2. Upload → Select `glpi-support-bot.zip`
3. Review and approve
4. Setup policies → Add to users

**Para testing personal:**

1. Teams → Apps → Upload a custom app
2. Select `glpi-support-bot.zip`
3. Add

## 7. Migraciones de Base de Datos

### 7.1 Primera Instalación

```bash
# Entrar al contenedor
docker-compose exec api bash

# Ejecutar migraciones
alembic upgrade head
```

### 7.2 Crear Nueva Migración

```bash
# Después de cambiar modelos
alembic revision --autogenerate -m "descripcion_del_cambio"

# Aplicar
alembic upgrade head
```

## 8. Configuración de n8n (Opcional)

### 8.1 Iniciar n8n

```bash
docker-compose --profile n8n up -d n8n
```

### 8.2 Importar Workflows

1. Acceder a `http://tu-servidor:5678`
2. Settings → Import workflow
3. Importar desde `n8n_flows/`

### 8.3 Configurar Credenciales en n8n

- GLPI App Token
- Backend Webhook Token
- Variables de entorno

## 9. Monitoreo y Mantenimiento

### 9.1 Logs

```bash
# Ver logs en tiempo real
docker-compose logs -f api

# Últimos 100 logs
docker-compose logs --tail=100 api
```

### 9.2 Backup

```bash
# Backup de base de datos
docker-compose exec db pg_dump -U postgres glpi_teams > backup.sql

# Restaurar
cat backup.sql | docker-compose exec -T db psql -U postgres glpi_teams
```

### 9.3 Actualización

```bash
# Detener servicios
docker-compose down

# Actualizar código
git pull

# Reconstruir y reiniciar
docker-compose build
docker-compose up -d

# Aplicar migraciones
docker-compose exec api alembic upgrade head
```

## 10. Troubleshooting

### 10.1 Bot no responde

1. Verificar endpoint en Azure Bot Service
2. Revisar logs: `docker-compose logs api`
3. Verificar credenciales de Azure

### 10.2 Error de autenticación GLPI

1. Verificar tokens en GLPI
2. Probar manualmente:
```bash
curl -X GET "https://tu-glpi.com/apirest.php/initSession" \
  -H "App-Token: tu_app_token" \
  -H "Authorization: user_token tu_user_token"
```

### 10.3 Notificaciones no llegan

1. Verificar conversation reference guardado
2. Revisar permisos del bot en Teams
3. Verificar polling service activo

### 10.4 Errores de base de datos

```bash
# Verificar conexión
docker-compose exec api python -c "from app.database import *; print('OK')"

# Reiniciar PostgreSQL
docker-compose restart db
```
