#!/bin/bash

set -euo pipefail

archivoRequerimientos="requirements.txt"

pip freeze >| ${archivoRequerimientos}
echo "✅ El archivo «${archivoRequerimientos}» ha sido actualizado."
echo "✅ Todas las dependencias del proyecto están registradas."