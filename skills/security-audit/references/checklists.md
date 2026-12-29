# Checklists de referencia para auditoría de seguridad

Listas de comprobación complementarias para los pasos 2, 3, 4 y 5 de [SKILL.md](../SKILL.md).

## 1. Web y API (AppSec)

- **SSRF:** validar esquema (`https` o lista blanca), resolver DNS y bloquear rangos privados RFC 1918, loopback (`127.0.0.0/8`, `::1`), link-local/metadata (`169.254.169.254`) y ULA IPv6 (`fc00::/7`) en cada redirección.
- **Path traversal:** resolver ruta canónica (`realpath` / `Path.resolve()`) y comprobar que permanece dentro del directorio base permitido antes de leer, escribir o extraer archivos (Zip Slip).
- **XSS y plantillas:** usar auto-escaping por defecto; evitar `innerHTML`, `outerHTML`, `dangerouslySetInnerHTML`, `v-html`, `{@html` y `@Html.Raw`. Si se renderiza HTML de terceros, sanitizar con librería dedicada (como DOMPurify) y aplicar CSP sin `unsafe-inline` ni `unsafe-eval`.
- **CORS y cabeceras:** nunca combinar origen reflejado o `*` con `Access-Control-Allow-Credentials: true`. Revisar `X-Content-Type-Options: nosniff`, `Frame-Ancestors` / `X-Frame-Options` y `Strict-Transport-Security`.
- **Subprocesos e inyección de argumentos:** preferir APIs nativas frente a invocar shell. Usar listas de argumentos (`shell=False`, `ArgumentList` en .NET, `Command::new("bin").arg(...)` en Rust, `exec.Command("bin", ...)` en Go) e insertar `--` antes de rutas, nombres de archivo o argumentos controlados por el usuario.
- **Autenticación, sesión y OAuth/OpenIddict:**
  - Verificar algoritmo de firma JWT (rechazar `alg: none` y confusión RS256/HS256), `iss`, `aud`, `exp` y `nbf`.
  - Exigir PKCE (`S256`) en flujos públicos OAuth 2.0/OIDC y validar `redirect_uri` por coincidencia exacta.
  - Cookies de sesión con `HttpOnly`, `Secure` y `SameSite=Lax` o `Strict`; protección CSRF en mutaciones basadas en cookies.
  - Validar autorización a nivel de objeto y acción en el servidor (evitar IDOR y escalada vertical/horizontal).
- **SQLi y aislamiento (RLS):** consultas parametrizadas al 100%, sin interpolar identificadores o filtros sin lista blanca. En bases multitenant con PostgreSQL, verificar `ENABLE ROW LEVEL SECURITY`, `FORCE ROW LEVEL SECURITY` y que el rol de aplicación no tenga `BYPASSRLS`.

## 2. Contenedores y Docker

- **Imágenes base fijadas:** usar tags específicos junto con digest inmutable (`FROM imagen:version@sha256:...`), evitando `:latest` o tags flotantes.
- **Usuario sin privilegios:** crear un usuario dedicado y declarar `USER <uid>` en la etapa final; nunca dejar la etapa final como `root` (`USER 0`).
- **Construcción limpia:** usar builds multi-stage para excluir compiladores y herramientas de red de la imagen final; evitar `curl ... | sh` y `ADD` sobre URLs remotas.
- **Secretos en build:** no pasar credenciales mediante `ARG` ni `ENV` persistentes; usar `--mount=type=secret` en BuildKit y revisar `.dockerignore` (excluir `.git`, `.env`, claves privadas).
- **Ejecución segura:** preferir `read_only: true`, `cap_drop: [ALL]`, `no-new-privileges: true`, límites de memoria/CPU y no montar `/var/run/docker.sock` salvo necesidad justificada.

## 3. Android Manifest y empaquetado móvil

- **Flags de aplicación:** asegurar `android:debuggable="false"`, `android:usesCleartextTraffic="false"` y `android:allowBackup="false"` (o reglas `fullBackupContent` / `dataExtractionRules` restrictivas).
- **Componentes exportados:** revisar cada `activity`, `service`, `receiver` y `provider` con `android:exported="true"` o con `intent-filter`. Todo componente exportado que no sea el lanzador principal debe exigir un permiso adecuado (`android:permission`) y validar los extras/URI recibidos.
- **ContentProviders y WebViews:** comprobar `grantUriPermissions`, evitar rutas abiertas en `FileProvider`, desactivar acceso a archivos locales y JavaScript innecesario en `WebView`.
- **Permisos mínimos:** justificar cada permiso peligroso (`ACCESS_FINE_LOCATION`, `READ_SMS`, `READ_CONTACTS`, `CAMERA`, `RECORD_AUDIO`, `REQUEST_INSTALL_PACKAGES`, `QUERY_ALL_PACKAGES`, `MANAGE_EXTERNAL_STORAGE`).
- **Red y certificados:** definir `android:networkSecurityConfig` bloqueando tráfico HTTP en claro y certificados de usuario en compilaciones de producción.

## 4. Cadena de suministro MCP (`.mcp.json` y servidores de herramientas)

- **Runners con versión exacta:** nunca ejecutar paquetes flotantes con `npx -y paquete` ni `uvx paquete` sin fijar versión exacta (`npx -y @scope/paquete@1.2.3`, `uvx paquete==1.2.3`) o binario local verificado por hash.
- **Cero envoltorios de shell:** evitar `command` apuntando a `sh`, `bash`, `cmd` o `powershell` con `-c`/`/c`. Invocar directamente el binario del servidor con un array `args` estático.
- **Secretos fuera de `.mcp.json`:** no incrustar tokens, claves API ni contraseñas en `env` ni en `args`. Referenciar variables del entorno del usuario (`${API_TOKEN}`) o cargar desde un gestor de secretos externo.
- **Mínimo privilegio en rutas y red:** limitar directorios permitidos en servidores de filesystem a la carpeta del proyecto (nunca `/` ni `$HOME` completo) y exigir TLS + autenticación en servidores MCP remotos HTTP/SSE.
- **Defensa contra prompt injection en herramientas:** revisar descripciones y salidas de servidores MCP de terceros antes de darles permisos de escritura, red o ejecución de comandos.

## 5. Higiene de secretos e historial Git

- **Código y configuración:** prohibir claves, tokens o contraseñas en código, Dockerfiles, workflows CI, `.mcp.json` o archivos `.env` versionados. Mantener solo plantillas `.env.example` con marcadores vacíos.
- **Historial Git:** inspeccionar commits anteriores con `gitleaks detect` o `git log -p -S <prefijo>`.
- **Respuesta ante fuga:** revocar y rotar primero la credencial comprometida; reescribir el historial (`git filter-repo`) solo como medida secundaria tras invalidar el secreto.

## 6. Triaje de hallazgos externos y de homelab (escáneres automáticos / Artex)

Al revisar informes de herramientas automatizadas de pentest o escaneo de red sobre infraestructura propia, evalúa cada hallazgo en cuatro pasos antes de proponer cambios:

1. **Superficie de exposición real:**
   - **Internet público directo:** máxima prioridad.
   - **Detrás de túnel Zero Trust / proxy autenticado (p. ej. Cloudflare Access):** validar que el origen no es accesible saltándose el proxy y que las rutas heredadas sin uso están retiradas.
   - **Solo LAN privada o loopback (`127.0.0.1`):** evaluar riesgo real de movimiento lateral; no mezclar con hallazgos públicos.
2. **Verificación en solo lectura de la configuración efectiva:**
   - Comprobar el estado real en lugar de asumir por archivos estáticos (p. ej. `sshd -T`, `ss -tlnp`, políticas activas del túnel o firewall).
   - Confirmar si el servicio reportado sigue en uso o debe retirarse en lugar de parchearse.
3. **Seguridad operativa y anti-bloqueo (lockout):**
   - Antes de desactivar autenticación por contraseña (`PasswordAuthentication no`), verificar que las claves SSH funcionan en sesión paralela y que existe respaldo o acceso de recuperación.
   - Antes de cerrar puertos o cambiar reglas de firewall/proxy, validar qué clientes legítimos dependen de ellos.
4. **Decisión documentada por hallazgo:**
   - **Corregir ya:** expuesto o explotable con impacto alto y remediación segura verificada.
   - **Mitigar / retirar:** servicio obsoleto que conviene apagar o mover detrás de Zero Trust/LAN.
   - **Aceptar con control compensatorio:** hallazgo interno cubierto por aislamiento de red o autenticación en capa superior.
   - **Falso positivo:** descartado con evidencia técnica reproducible.

## 7. Cumplimiento normativo (opcional, bajo demanda)

Aplicar únicamente cuando el proyecto encaje en el ámbito regulado correspondiente.

### RGPD / GDPR (con foco en Art. 9)
- **Base legal y categorías especiales (Art. 9):** si se procesan datos de salud, biométricos u otras categorías especiales, confirmar base jurídica explícita, minimización de campos y cifrado en tránsito y en reposo.
- **Aislamiento y retención:** separar datos identificativos de telemetría/logs (cero PII en trazas o prompts enviados a terceros sin contrato DPA) y definir plazos de borrado o anonimización.
- **Derechos y auditoría:** comprobar trazabilidad de accesos a datos sensibles y mecanismos para exportación o supresión.

### ENS (Esquema Nacional de Seguridad)
- **Control de acceso y trazabilidad:** autenticación robusta (MFA en accesos privilegiados), principio de mínimo privilegio y registros de auditoría inmutables con hora sincronizada y retención definida.
- **Criptografía y segregación:** algoritmos vigentes (TLS 1.2/1.3, AES-GCM, SHA-256+), separación de entornos (desarrollo/pruebas sin datos reales de producción) y gestión de vulnerabilidades/parches.
- **Continuidad:** copias de seguridad cifradas, probadas y aisladas del entorno principal.

### EU AI Act (con foco en Art. 50)
- **Transparencia ante usuarios finales:** informar de forma clara y visible cuando una persona interactúa directamente con un sistema de IA, salvo que resulte obvio por el contexto.
- **Contenido sintético:** marcar audio, imagen, vídeo o texto generado/manipulado por IA en formato legible por máquina cuando aplique según el caso de uso y etiquetar contenido de interés público o deepfakes.
- **Trazabilidad operativa:** mantener registro de modelos, versiones, límites conocidos y supervisión humana en flujos que apoyen decisiones con impacto sobre personas.
