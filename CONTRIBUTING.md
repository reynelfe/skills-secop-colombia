# Contribuir

1. Describe el caso de investigación que buscas mejorar y qué fuente oficial lo respalda.
2. Si cambias un filtro o un campo, verifica el esquema de la API y añade una prueba con datos sintéticos. No pegues cédulas, contratos privados, credenciales, archivos de oferta ni expedientes descargados.
3. Conserva la diferencia entre la fecha de extracción, la fase del aviso y el cronograma oficial. No conviertas una coincidencia estadística en prueba de habilitación o disponibilidad.
4. Ejecuta `python -m unittest discover -s tests -v` en un entorno con `pip install -e '.[mcp]'`. Cualquier consulta opcional en vivo debe ser pequeña y usar las fuentes oficiales.

Antes de publicar el repositorio, revisa manualmente `git status --short`, `git ls-files` y cualquier artefacto de compilación. En CI no envíes tokens a consultas de integración. No añadas herramientas para iniciar sesión, eludir validaciones, radicar ofertas o modificar SECOP.
