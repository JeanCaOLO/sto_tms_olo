#!/usr/bin/env bash
# Ejecutar con un usuario ADMINISTRADOR de IAM (ext.claude no tiene iam:CreatePolicy/AttachGroupPolicy).
# Solo CONCEDE permisos (no deniega nada): nadie queda bloqueado. La obligatoriedad se aplica aparte (exigir-mfa-politica.json).
set -euo pipefail
ACCOUNT=758837481569
POLICY=AutogestionarMFA
aws iam create-policy --policy-name "$POLICY" --policy-document file://infra/iam/autogestionar-mfa-politica.json
ARN="arn:aws:iam::${ACCOUNT}:policy/${POLICY}"
# Grupos que contienen a los usuarios de consola (los usuarios de servicio no usan consola y no la necesitan).
for g in CP-Mayoreo-Sandbox-Devs sim-web-equipo Admin; do
  aws iam attach-group-policy --group-name "$g" --policy-arn "$ARN"
done
# Usuarios de consola que no pertenecen a esos grupos: ninguno hoy. Verificar con: aws iam list-groups-for-user --user-name <u>
