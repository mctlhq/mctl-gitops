# The inputs from Vault arrive as TF_VAR_* from Secrets that ESO fills (see
# the pod in ../templates/_pod.tpl). None of them has a default: a run
# without them fails instead of planning against an empty input.
# github_login_client_ids is not one of them; it is declared in this root.

variable "tenant_users" {
  description = <<-EOT
    JSON object, one key per platform tenant. Each value is the tenant's
    Vault secret secret/platform/zitadel/users/<tenant> as JSON: one field
    per user name, each a JSON-encoded {email, first_name, last_name,
    preferred_language, argocd, vault, workflows, kubectl, anthropic,
    github_login}; argocd, vault, workflows and kubectl (optional, default
    false) grant the tenant's Argo CD role (argocd.tf), Vault role
    (vault.tf), Argo Workflows role (workflows.tf) and kubectl role
    (kubernetes.tf); anthropic (optional, default false) grants the
    Anthropic `users` role (anthropic.tf); github_login (optional) is the user's GitHub login, for the
    mctl:github_login claim (github-login.tf). This repository is public, so
    personal data never appears in it.
  EOT
  type        = string

  # An empty object is a failed read, not "no tenants": a mistyped Vault path
  # or a find that matched nothing must stop the run, not plan zero users
  # (and later, deletions). Retiring the last tenant is a reviewed change to
  # this rule.
  validation {
    condition     = can(jsondecode(var.tenant_users)) && length(keys(jsondecode(var.tenant_users))) > 0
    error_message = "tenant_users must be a non-empty JSON object; zitadel-iac-users resolved no tenants from Vault secret/platform/zitadel/users/*."
  }

  # A tenant is one with users: an empty object, a list or any other shape
  # would pass the per-user checks below as "no users".
  validation {
    condition = try(alltrue([
      for tenant, fields in jsondecode(var.tenant_users) : length(keys(jsondecode(fields))) > 0
    ]), false)
    error_message = "Every tenant in Vault secret/platform/zitadel/users/* must be a JSON object with at least one user."
  }

  # Every string field is a real JSON string: trimspace() and regex() would
  # take a boolean or a number as one. Only a string's JSON encoding starts
  # with a quote. A record that is not an object fails here too: it has no
  # fields to read. A null or empty string is malformed, not "unset": ZITADEL
  # would get an empty attribute, or the provider its default language.
  validation {
    condition = try(alltrue(flatten([
      for tenant, fields in jsondecode(var.tenant_users) : [
        for user_name, attrs in jsondecode(fields) : concat(
          [
            for name in ["email", "first_name", "last_name"] :
            can(regex("^\"", jsonencode(jsondecode(attrs)[name]))) && length(trimspace(jsondecode(attrs)[name])) > 0
          ],
          [contains(keys(jsondecode(attrs)), "preferred_language") ? (
            can(regex("^\"", jsonencode(jsondecode(attrs).preferred_language))) && length(trimspace(jsondecode(attrs).preferred_language)) > 0
          ) : true],
        )
      ]
    ])), false)
    error_message = "An entry in Vault secret/platform/zitadel/users/* is not a JSON object, lacks a non-empty string email, first_name or last_name, or has a preferred_language that is not a non-empty string."
  }

  # github_login, when present, must be a GitHub login: 1-39 letters, digits
  # and single inner hyphens. Anything else (an empty string, an e-mail, null
  # or another type) is malformed, not "unset", and stops the run.
  validation {
    condition = try(alltrue(flatten([
      for tenant, fields in jsondecode(var.tenant_users) : [
        for user_name, attrs in jsondecode(fields) : contains(keys(jsondecode(attrs)), "github_login") ? (
          can(regex("^\"", jsonencode(jsondecode(attrs).github_login))) &&
          length(jsondecode(attrs).github_login) <= 39 &&
          can(regex("^[A-Za-z0-9]+(-[A-Za-z0-9]+)*$", jsondecode(attrs).github_login))
        ) : true
      ]
    ])), false)
    error_message = "A github_login in Vault secret/platform/zitadel/users/* is not a GitHub login (1-39 letters, digits and single inner hyphens)."
  }

  # An opt-in, when present, is a JSON boolean. Anything else ("true", 1,
  # null) is malformed, not "no": read as "no" it would withhold the grant
  # silently, or plan the deletion of one already held.
  validation {
    condition = try(alltrue(flatten([
      for tenant, fields in jsondecode(var.tenant_users) : [
        for user_name, attrs in jsondecode(fields) : [
          for flag in ["argocd", "vault", "workflows", "kubectl", "anthropic"] :
          # == is false across types, so this admits booleans only.
          try(jsondecode(attrs)[flag], false) == true || try(jsondecode(attrs)[flag], false) == false
        ]
      ]
    ])), false)
    error_message = "An argocd, vault, workflows, kubectl or anthropic field in Vault secret/platform/zitadel/users/* is not a JSON boolean (true or false)."
  }
}

variable "platform_admins" {
  description = <<-EOT
    The Vault secret secret/platform/zitadel/admins as JSON: one field per
    personal platform admin account in the MCTL organization, each a
    JSON-encoded {email, first_name, last_name, preferred_language, username,
    github_login, kubectl, kubectl_tenants} (admins.tf). The field name is the stable key of
    the account; `username`, optional, is its login name when it differs
    from the key; `github_login`, optional, is the admin's GitHub
    login, as for tenant users (github-login.tf); `kubectl`, optional
    (true), grants cluster-admin through kubectl sign-in (kubernetes.tf).
    `kubectl_tenants`, optional (list of existing tenant names), adds those
    tenant roles to an opted-in admin's Kubernetes grant; `photos`, optional
    (true), grants the Photos project (photos.tf). The retired
    `frappe` and `frappe_access` fields are ignored.
    This repository is public, so personal data never appears in it.
  EOT
  type        = string

  # An empty or malformed object is a failed read, not "no admins": planning
  # it would remove every personal admin and their grants. Retiring the last
  # personal admin is a reviewed change to this rule. A key and a user name
  # are plain handles: no "@", so they cannot collide with a break-glass
  # login name, and never mctl-admin, which already exists. `username`, when
  # present, must be such a handle too (a present but empty or non-string
  # value is malformed, not "unset"), and the resulting login names must be
  # unique: ZITADEL would refuse the second one mid-apply.
  validation {
    condition = try(
      length(keys(jsondecode(var.platform_admins))) > 0 && alltrue([
        for key, attrs in jsondecode(var.platform_admins) :
        can(regex("^[a-z0-9][a-z0-9._-]*$", key)) && key != "mctl-admin" &&
        # As for tenant users: only a JSON string's encoding starts with a quote.
        alltrue([
          for name in ["email", "first_name", "last_name"] :
          can(regex("^\"", jsonencode(jsondecode(attrs)[name]))) && length(trimspace(jsondecode(attrs)[name])) > 0
        ]) &&
        (contains(keys(jsondecode(attrs)), "username") ? (
          can(regex("^\"", jsonencode(jsondecode(attrs).username))) &&
          can(regex("^[a-z0-9][a-z0-9._-]*$", jsondecode(attrs).username)) &&
          jsondecode(attrs).username != "mctl-admin"
        ) : true)
      ]) &&
      length(distinct([
        for key, attrs in jsondecode(var.platform_admins) :
        contains(keys(jsondecode(attrs)), "username") ? jsondecode(attrs).username : key
      ])) == length(keys(jsondecode(var.platform_admins))),
      false,
    )
    error_message = "platform_admins must be a non-empty JSON object of key => JSON object {email, first_name, last_name, optional username}, all non-empty strings, with lowercase [a-z0-9._-] keys and usernames that are unique and not mctl-admin; zitadel-iac-admins resolved none from Vault secret/platform/zitadel/admins, or an entry is malformed."
  }

  # As for tenant users (tenant_users above).
  validation {
    condition = try(alltrue([
      for key, attrs in jsondecode(var.platform_admins) : contains(keys(jsondecode(attrs)), "github_login") ? (
        can(regex("^\"", jsonencode(jsondecode(attrs).github_login))) &&
        length(jsondecode(attrs).github_login) <= 39 &&
        can(regex("^[A-Za-z0-9]+(-[A-Za-z0-9]+)*$", jsondecode(attrs).github_login))
      ) : true
    ]), false)
    error_message = "A github_login in Vault secret/platform/zitadel/admins is not a GitHub login (1-39 letters, digits and single inner hyphens)."
  }

  # As for tenant users: the language is optional, a non-empty string if present.
  validation {
    condition = try(alltrue([
      for key, attrs in jsondecode(var.platform_admins) : contains(keys(jsondecode(attrs)), "preferred_language") ? (
        can(regex("^\"", jsonencode(jsondecode(attrs).preferred_language))) && length(trimspace(jsondecode(attrs).preferred_language)) > 0
      ) : true
    ]), false)
    error_message = "A preferred_language in Vault secret/platform/zitadel/admins is not a non-empty string."
  }

  # As for tenant users. kubectl_tenants, when present, is a list of strings:
  # read as "none" it would silently drop tenant roles from the grant.
  validation {
    condition = try(alltrue(flatten([
      for key, attrs in jsondecode(var.platform_admins) : concat(
        [
          for flag in ["photos", "kubectl"] :
          try(jsondecode(attrs)[flag], false) == true || try(jsondecode(attrs)[flag], false) == false
        ],
        [
          # concat() admits a list only; the fallback admits an absent field.
          try(
            alltrue([for t in concat(jsondecode(attrs).kubectl_tenants, []) : can(regex("^\"", jsonencode(t)))]),
            !contains(keys(jsondecode(attrs)), "kubectl_tenants"),
          ),
        ],
      )
    ])), false)
    error_message = "An entry in Vault secret/platform/zitadel/admins has a photos or kubectl field that is not a JSON boolean, or a kubectl_tenants field that is not a list of strings."
  }
}

variable "family_users" {
  description = <<-EOT
    The Vault secret secret/platform/zitadel/family as JSON: one field per
    family member, keyed by an opaque handle (p1, p2, ...), each a
    JSON-encoded {email, first_name, last_name, preferred_language, photos}
    (photos.tf). The handle shows up in this public repository (allowedDeletes)
    and in plan logs, so it is never a name. The e-mail address is the login
    name. `preferred_language` is optional ("en", the default, or "ru");
    `photos` (true or false) decides whether the person holds the Photos grant.
  EOT
  type        = string
  sensitive   = true

  # An empty or malformed object is a failed read, not "nobody": planning it
  # would remove every family account. Retiring the last one is a reviewed
  # change to this rule. An @mctl.ai address is refused: those belong to the
  # customers organization and the platform's own accounts, and Immich links
  # an OAuth sign-in to an existing account by e-mail address. Lower case and
  # distinct, since ZITADEL login names are not case-sensitive. The error
  # message carries no value from the secret.
  validation {
    condition = try(
      length(keys(jsondecode(var.family_users))) > 0 && alltrue([
        for handle, attrs in jsondecode(var.family_users) :
        can(regex("^p[0-9]+$", handle)) &&
        # As for tenant users: only a JSON string's encoding starts with a quote.
        alltrue([
          for name in ["email", "first_name", "last_name"] :
          can(regex("^\"", jsonencode(jsondecode(attrs)[name])))
        ]) &&
        can(regex("^[^@[:space:]]+@[^@[:space:]]+\\.[^@[:space:]]+$", jsondecode(attrs).email)) &&
        jsondecode(attrs).email == lower(jsondecode(attrs).email) &&
        !endswith(jsondecode(attrs).email, "@mctl.ai") &&
        length(trimspace(jsondecode(attrs).first_name)) > 0 &&
        length(trimspace(jsondecode(attrs).last_name)) > 0 &&
        # Compared in encoded form, so only the two strings themselves pass.
        (contains(keys(jsondecode(attrs)), "preferred_language") ? contains(["\"en\"", "\"ru\""], jsonencode(jsondecode(attrs).preferred_language)) : true) &&
        # == is false across types, so this admits booleans only.
        (jsondecode(attrs).photos == true || jsondecode(attrs).photos == false)
      ]) &&
      length(distinct([for handle, attrs in jsondecode(var.family_users) : jsondecode(attrs).email])) == length(keys(jsondecode(var.family_users))),
      false,
    )
    error_message = "family_users must be a non-empty JSON object of handle (p1, p2, ...) => JSON {email, first_name, last_name, optional preferred_language en|ru, photos true|false}, with unique lowercase e-mail addresses outside @mctl.ai; zitadel-iac-family resolved none from Vault secret/platform/zitadel/family, or an entry is malformed."
  }
}

variable "family_synced_at" {
  description = <<-EOT
    When ESO last rendered the family Secret (RFC 3339), written by the
    template of ExternalSecret zitadel-iac-family next to family.json. ESO
    keeps the old Secret when it cannot read Vault, so a stamp that stops
    moving is the only sign the run has of it (photos.tf refuses an old one).
  EOT
  type        = string
}

variable "github_login_client_ids" {
  description = <<-EOT
    OIDC client IDs that receive the mctl:github_login claim
    (github-login.tf) in addition to the portal's own clients, which
    portal.tf adds by reference. Empty, only the portal's clients receive
    it.
  EOT
  type        = list(string)
  default     = []

  validation {
    condition     = alltrue([for id in var.github_login_client_ids : length(trimspace(id)) > 0]) && length(distinct(var.github_login_client_ids)) == length(var.github_login_client_ids)
    error_message = "github_login_client_ids must list distinct, non-empty client IDs."
  }
}

variable "smtp_password" {
  description = "The Resend API key ZITADEL sends mail with (SMTP password)."
  type        = string
  sensitive   = true
}

variable "customers_github_idp" {
  description = <<-EOT
    The GitHub OAuth App of the customers organization's IdP (customers.tf),
    as JSON {client_id, client_secret}: the Vault secret
    secret/platform/zitadel/github-idp, through ExternalSecret
    zitadel-iac-github-idp. The secret is write-only in the provider and
    never enters the state.
  EOT
  type        = string
  sensitive   = true

  # A missing or empty field is a failed read, not "no IdP": planning it
  # would rewrite the IdP with an empty credential and break every customer
  # sign-in.
  validation {
    condition = try(
      alltrue([
        for name in ["client_id", "client_secret"] :
        can(regex("^\"", jsonencode(jsondecode(var.customers_github_idp)[name]))) && length(trimspace(jsondecode(var.customers_github_idp)[name])) > 0
      ]),
      false
    )
    error_message = "customers_github_idp must be JSON {client_id, client_secret} with both non-empty; zitadel-iac-github-idp resolved nothing usable from Vault secret/platform/zitadel/github-idp."
  }
}

variable "customers_google_idp_enabled" {
  description = <<-EOT
    Adds a Google IdP to the customers organization next to GitHub
    (mctlhq/mctl-api#1079). Off by default. Turn it on only once the mctl-api
    release that handles Google in the identity hook AND resolves Google
    customers to principals is live (mctl-api#1079 slices 1 and 2), and
    ZITADEL_HOOK_GOOGLE_IDP_ID reaches mctl-api from the hook Secret. Earlier,
    the hook fails closed (the create gate refuses every Google link) but
    the button would only produce refusals.
  EOT
  type        = bool
  default     = false
}

variable "customers_google_idp" {
  description = <<-EOT
    The Google OAuth client of the customers organization's Google IdP, as
    JSON {client_id, client_secret}: Vault secret/platform/zitadel/google-idp
    through ExternalSecret zitadel-iac-google-idp. Optional (empty) while
    customers_google_idp_enabled is false. The secret is write-only in the
    provider and never enters the state.
  EOT
  type        = string
  sensitive   = true
  default     = ""

  # Empty is "not provided"; anything else must be complete. Whether it may
  # be empty is decided by the IdP's precondition (customers.tf), which can
  # see customers_google_idp_enabled.
  validation {
    condition = var.customers_google_idp == "" || try(
      alltrue([
        for name in ["client_id", "client_secret"] :
        can(regex("^\"", jsonencode(jsondecode(var.customers_google_idp)[name]))) && length(trimspace(jsondecode(var.customers_google_idp)[name])) > 0
      ]),
      false
    )
    error_message = "customers_google_idp must be empty or JSON {client_id, client_secret} with both non-empty (zitadel-iac-google-idp, Vault secret/platform/zitadel/google-idp)."
  }
}

variable "identity_hook_login_client_user_id" {
  description = <<-EOT
    The caller id the identity hook's creation gate allows to create
    `customers` accounts: Login V2's API identity, as ZITADEL puts it in an
    execution payload's `userID`. Login V2 authenticates as the System API
    user `login-client` (infra-components/identity/zitadel/login-service-key.yaml).
    A System API user lives in the runtime configuration, not in the
    database, so no provider data source can look it up; it is a value here.
  EOT
  type        = string
  default     = "login-client"
  # Phase 0 confirmed: against ZITADEL v4.19.2 the execution payload's
  # userID for Login V2 is this literal, not a numeric id; a numeric value
  # made the gate refuse sign-up. Change it only if the System API user is
  # renamed or Login V2 moves to a machine user. A wrong value fails closed:
  # the gate refuses every customers account creation.

  validation {
    condition     = length(trimspace(var.identity_hook_login_client_user_id)) > 0
    error_message = "identity_hook_login_client_user_id must not be empty: the gate would match no caller and refuse every customers account."
  }
}

# Customers rollout phase 3 toggles (customers_executions.tf). One per
# change, in order, each after the previous step's smoke test.
variable "identity_hook_token_functions_enabled" {
  description = "Phase 3.1: route preuserinfo and preaccesstoken to the identity hook (non-interrupting)."
  type        = bool
  default     = false
}

variable "identity_hook_create_gate_enabled" {
  description = "Phase 3.2: gate every user-creating, IdP-linking and user-metadata-writing method through the identity hook. Interrupting and instance-wide."
  type        = bool
  default     = false
}

variable "identity_hook_intent_enabled" {
  description = "Phase 3.3: the intent response hook, and account creation on the customers GitHub IdP. Requires the create gate."
  type        = bool
  default     = false
}
