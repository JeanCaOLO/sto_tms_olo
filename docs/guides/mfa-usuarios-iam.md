# MFA obligatorio para los usuarios IAM de la cuenta 758837481569

Estado al 2026-11-27: de 19 usuarios IAM solo `nguerrero` tiene MFA. Ocho usuarios entran a la consola
(`ext.ccampos`, `ext.claude`, `ext.earambulet`, `ext.ecandelo`, `ext.garcila`, `ext.gperez`, `jtarazon`, `nguerrero`);
los otros 11 son usuarios de servicio (solo access key: n8n, fabric, deploys).

## Paso 0 (antes de exigir): permitir que cada quien gestione su MFA
`infra/iam/autogestionar-mfa-politica.json` solo CONCEDE permisos (crear/activar/resincronizar su propio MFA y cambiar su
contraseña); no deniega nada. `infra/iam/aplicar-autogestion-mfa.sh` la crea y la adjunta a los grupos que ya existen
(`CP-Mayoreo-Sandbox-Devs`: ext.ccampos, ext.claude, ext.gperez, jtarazon, nguerrero; `sim-web-equipo`: ext.ecandelo;
`Admin`: ext.earambulet, ext.garcila, nguerrero). Lo ejecuta un administrador de IAM; `ext.claude` no puede
(`iam:CreatePolicy`, `iam:AttachGroupPolicy`, `iam:PutUserPolicy` sin permiso).

## Por qué hace falta un administrador
`ext.claude` no puede crear políticas ni grupos de IAM (`iam:CreatePolicy`, `iam:CreateGroup` y `iam:PutGroupPolicy`
están denegados), y el MFA de cada persona solo se registra con su propio teléfono. Esto lo aplica quien administre IAM.

## La política
`infra/iam/exigir-mfa-politica.json`. Permite a cada usuario registrar y administrar **su propio** MFA y deniega todo
lo demás mientras la sesión no tenga MFA. Usa `BoolIfExists`, así que también bloquea llamadas con access key sin MFA:
**por eso NO se adjunta a los usuarios de servicio ni a `ext.claude`** (se les cortaría el acceso por llaves).

## Pasos (administrador de IAM)
1. Crear la política administrada:
   `aws iam create-policy --policy-name ExigirMFA --policy-document file://infra/iam/exigir-mfa-politica.json`
2. Crear el grupo y adjuntarla:
   `aws iam create-group --group-name consola-con-mfa`
   `aws iam attach-group-policy --group-name consola-con-mfa --policy-arn arn:aws:iam::758837481569:policy/ExigirMFA`
3. **Avisar primero** a cada persona y pedirle que registre su MFA (paso siguiente) ANTES de agregarla al grupo.
4. Agregar a los usuarios de consola:
   `for u in ext.ccampos ext.earambulet ext.ecandelo ext.garcila ext.gperez jtarazon; do aws iam add-user-to-group --group-name consola-con-mfa --user-name $u; done`
   (`nguerrero` ya tiene MFA; se agrega igual.)
5. Cada persona registra su MFA: consola AWS → su nombre → *Security credentials* → *Assign MFA device* → app autenticadora.
   Mientras no lo haga, la política solo le deja hacer eso.

## Usuarios de servicio y ext.claude
- Los 11 usuarios de servicio y `ext.claude` no usan consola con contraseña; el MFA no aplica a sus llaves.
  Para ellos: rotar las access keys (hay usuarios con 2 llaves: `dm-viaticos-dev-local-reader`, `Editson`, `nguerrero`),
  desactivar las que no se usen y, si ningún humano entra con ellos, quitar el perfil de consola de `ext.claude`.
- `ext.claude` tiene perfil de consola y llave: o se le quita la consola, o se le registra MFA y se usa `aws sts get-session-token`
  con el código. No lo agregues al grupo sin resolver esto.

## Verificación
`aws iam list-mfa-devices --user-name <usuario>` debe devolver un dispositivo para cada usuario de consola;
`aws iam get-account-summary --query SummaryMap.AccountMFAEnabled` solo mide el usuario raíz (ahora 0): activa también MFA en root.
