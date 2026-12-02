# Revisión OWASP Top 10:2025 — GeoSlope Review

Fuente: https://owasp.org/Top10/2025/ . Revisión estática preliminar; no equivale a certificación, pentest ni aprobación de las diez categorías. Todos los riesgos conservan verificaciones pendientes. La ejecución CI publica esta matriz y los reportes técnicos por separado.

| Código | Categoría oficial | Control identificado | Verificación pendiente |
| --- | --- | --- | --- |
| A01:2025 | Broken Access Control | RBAC, guard/authorize, tests/test_phase7_security.py | Probar acceso cruzado a objetos y roles en PostgreSQL. |
| A02:2025 | Security Misconfiguration | scripts/audit_release.py; higiene de archivos y secretos | Verificar TLS, configuración Render, permisos y cabeceras. |
| A03:2025 | Software Supply Chain Failures | pip-audit, pip check, npm audit, lockfile Three.js | Revisar pinning de Actions y worker Chronos: 9 avisos históricos fuera del runtime web. |
| A04:2025 | Cryptographic Failures | Argon2id, AES-GCM, test_argon2_cipher_hashes_and_no_plaintext_secrets | Verificar gestión y rotación de claves en producción. |
| A05:2025 | Injection | Validación CSV, modelos de dominio, Bandit | Probar SQL parametrizado, XSS y entradas malformadas en entorno controlado. |
| A06:2025 | Insecure Design | RBAC, separación modular, validaciones | Documentar modelo de amenazas y límites de confianza. |
| A07:2025 | Authentication Failures | TOTP, bloqueo, expiración y recuperación de un uso; test_phase7_security.py | Validar sesión y MFA en entorno desplegado. |
| A08:2025 | Software or Data Integrity Failures | scripts/verify_integrity.py, SHA-256, verify_release_assets.py | Revisar procedencia y protección del manifiesto. |
| A09:2025 | Security Logging and Alerting Failures | test_audit_immutable_and_no_secrets_in_events, auditoría de autenticación | Verificar alertas, retención y auditoría en PostgreSQL. |
| A10:2025 | Mishandling of Exceptional Conditions | Excepciones de dominio, validación de datos | Probar indisponibilidad de DB/API, timeout y respuesta sin secretos. |

## Línea base comprobada

Ejecución 46707778731 (2026-12-01, commit 997823ea0b2e90b96582dda8df968aa75cbdc7b7): 286 pruebas aprobadas, cobertura 94.03%, 17 artefactos íntegros, Bandit sin hallazgos al umbral configurado, pip-audit sin vulnerabilidades conocidas en dependencias web. Worker experimental Chronos: 9 vulnerabilidades conocidas en un paquete; no habilitar hasta corregir y revalidar. Estos resultados corresponden al commit anterior, no al PR actual.

Evidencia: https://github.com/Milucaq/Geoslope_Review/actions/runs/46707778731

## Criterio de revisión

La matriz se verifica por presencia y estructura de las diez categorías, no por cumplimiento de sus controles. Los escáneres y pruebas existentes son controles técnicos independientes. Antes de uso comercial se requiere revisión manual y pruebas dinámicas autorizadas, incluyendo PostgreSQL y servicios externos. No utilizar credenciales reales en evidencias.
