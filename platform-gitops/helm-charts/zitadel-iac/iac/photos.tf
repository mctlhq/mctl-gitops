# Sign-in for the family photo archive (Immich, https://photos.mctl.ai).
#
# A project of its own in MCTL, with project_role_check and has_project_check:
# only a user holding a grant gets a token, so who may use Photos is decided
# here and not in Immich. Immich reads no role; any grant on the project
# passes, the role is its label. Never grant this project to the `customers`
# organization: anyone can create an account there.
#
# Family members live in an organization of their own, `family`, which holds
# the project through a project grant. They come from Vault
# secret/platform/zitadel/family (variable family_users), never from the
# tenants' path (users/*), which would hand them tenant grants on other
# projects. This repository is public: resource addresses carry only opaque
# handles, and every personal attribute is marked sensitive. The login name is
# the e-mail address, so a later delete or replace of a user prints it in the
# Job log (the provider does not mark login_names sensitive).
#
# Sign-in rules are the instance default's (login_policy.tf): every sign-in
# needs a WebAuthn authenticator, so a password alone never suffices. The
# organization has a login policy only to set where a sign-in without an
# application ends (zitadel_login_policy.family below).
#
# Platform admins hold Photos only if their Vault entry says "photos": true
# (variable platform_admins).
#
# The client secret ZITADEL generates goes from this state into the Secret
# photos/photos-oidc-zitadel, which the photos Application pre-creates and lets
# this Job's service account patch by name (as for forgejo.tf).

locals {
  photos_url = "https://photos.mctl.ai"

  # The handles are not personal; everything under them is.
  family_handles = toset(nonsensitive(keys(jsondecode(var.family_users))))
  family_users = {
    for handle in local.family_handles : handle => jsondecode(jsondecode(var.family_users)[handle])
  }
  family_photos_handles = toset([
    for handle in local.family_handles : handle
    if nonsensitive(local.family_users[handle].photos == true)
  ])

  # { admin key => user id } for the personal admins who opted in.
  photos_admin_user_ids = {
    for key, user in zitadel_human_user.platform_admin : key => user.id
    if try(local.platform_admins[key].photos, false) == true
  }
}

resource "zitadel_project" "photos" {
  org_id = local.mctl_org_id
  name   = "Photos"

  project_role_check = true
  has_project_check  = true

  lifecycle {
    precondition {
      condition     = length(data.zitadel_orgs.mctl.ids) == 1
      error_message = "Expected exactly one ZITADEL organization named \"MCTL\"."
    }
  }
}

resource "zitadel_project_role" "photos_user" {
  org_id       = local.mctl_org_id
  project_id   = zitadel_project.photos.id
  role_key     = "photos-user"
  display_name = "Photos user"
}

# Immich's web and mobile sign-in share one confidential client: the mobile app
# returns through the server (api/oauth/mobile-redirect). No post-logout URI:
# Immich sends only id_token_hint.
resource "zitadel_application_oidc" "immich" {
  org_id     = local.mctl_org_id
  project_id = zitadel_project.photos.id
  name       = "immich"

  app_type         = "OIDC_APP_TYPE_WEB"
  auth_method_type = "OIDC_AUTH_METHOD_TYPE_BASIC"
  grant_types      = ["OIDC_GRANT_TYPE_AUTHORIZATION_CODE"]
  response_types   = ["OIDC_RESPONSE_TYPE_CODE"]
  redirect_uris = [
    "${local.photos_url}/auth/login",
    "${local.photos_url}/user-settings",
    "${local.photos_url}/api/oauth/mobile-redirect",
  ]
  back_channel_logout_uri = "${local.photos_url}/api/oauth/backchannel-logout"
  access_token_type       = "OIDC_TOKEN_TYPE_BEARER"
  dev_mode                = false
  # Immich reads e-mail and name from the ID token or userinfo.
  id_token_userinfo_assertion = true
}

# Neither the client's credentials nor a grant may exist without the verified
# e-mail gate (photos-verified-email.tf): each depends on the triggers, so a
# failed trigger write leaves nothing usable.
resource "kubernetes_secret_v1_data" "photos_oidc" {
  metadata {
    name      = "photos-oidc-zitadel"
    namespace = "photos"
  }

  data = {
    client_id     = zitadel_application_oidc.immich.client_id
    client_secret = zitadel_application_oidc.immich.client_secret
  }

  field_manager = "zitadel-iac"
  # The Secret is created by Argo CD with no data; nothing else owns these
  # fields, so taking them over on the first apply is expected.
  force = true

  depends_on = [
    zitadel_trigger_actions.photos_verified_email_family,
    zitadel_trigger_actions.argocd_groups,
  ]
}

resource "zitadel_org" "family" {
  name = "family"

  lifecycle {
    precondition {
      condition     = !contains(keys(local.tenants), "family")
      error_message = "A tenant is named \"family\", which is the family organization's name."
    }
  }
}

# Where Login V2 sends a family member who finishes the invitation, or signs in,
# without an application to return to: the archive, not https://mctl.ai, which
# they have no access to.
#
# An organization login policy replaces the instance policy as a whole, so
# every other attribute is a reference to the instance default: it cannot
# differ, and a change there reaches family in the same apply. Never write a
# value here (tests/photos.tftest.hcl compares all of them).
resource "zitadel_login_policy" "family" {
  org_id               = zitadel_org.family.id
  default_redirect_uri = local.photos_url

  user_login                    = zitadel_default_login_policy.default.user_login
  allow_register                = zitadel_default_login_policy.default.allow_register
  allow_external_idp            = zitadel_default_login_policy.default.allow_external_idp
  allow_domain_discovery        = zitadel_default_login_policy.default.allow_domain_discovery
  force_mfa                     = zitadel_default_login_policy.default.force_mfa
  force_mfa_local_only          = zitadel_default_login_policy.default.force_mfa_local_only
  passwordless_type             = zitadel_default_login_policy.default.passwordless_type
  hide_password_reset           = zitadel_default_login_policy.default.hide_password_reset
  ignore_unknown_usernames      = zitadel_default_login_policy.default.ignore_unknown_usernames
  disable_login_with_email      = zitadel_default_login_policy.default.disable_login_with_email
  disable_login_with_phone      = zitadel_default_login_policy.default.disable_login_with_phone
  password_check_lifetime       = zitadel_default_login_policy.default.password_check_lifetime
  external_login_check_lifetime = zitadel_default_login_policy.default.external_login_check_lifetime
  mfa_init_skip_lifetime        = zitadel_default_login_policy.default.mfa_init_skip_lifetime
  second_factor_check_lifetime  = zitadel_default_login_policy.default.second_factor_check_lifetime
  multi_factor_check_lifetime   = zitadel_default_login_policy.default.multi_factor_check_lifetime
  second_factors                = zitadel_default_login_policy.default.second_factors
  multi_factors                 = zitadel_default_login_policy.default.multi_factors
  idps                          = zitadel_default_login_policy.default.idps
}

resource "zitadel_project_grant" "photos_family" {
  org_id         = local.mctl_org_id
  project_id     = zitadel_project.photos.id
  granted_org_id = zitadel_org.family.id
  role_keys      = [zitadel_project_role.photos_user.role_key]
}

# The mail a new family member receives (see messages.tf for the platform's).
# It goes out when the user is created, and its code is ZITADEL's e-mail
# verification code, valid for one hour by default: agree the time with the
# person. A new one can be requested on the page; that message is the instance
# default "invite user" text, which the provider cannot set per organization.
resource "zitadel_verify_email_message_text" "family_en" {
  org_id      = zitadel_org.family.id
  language    = "en"
  title       = "Family photos"
  pre_header  = "Set up sign-in for the family photo archive"
  subject     = "Family photos: set up your sign-in"
  greeting    = "Hello {{.DisplayName}},"
  text        = "An account for the family photo archive (photos.mctl.ai) was created for this e-mail address. Confirm it with the button below, or enter the code {{.Code}}. Then choose Passkeys: you sign in with your device's fingerprint, face or PIN, without a password. The code is valid for 1 hour; if it has expired, request a new one on the page. Your login name is {{.PreferredLoginName}}. If you did not expect this e-mail, ignore it."
  button_text = "Confirm and set up sign-in"
  footer_text = "MCTL, auth.mctl.ai"
}

resource "zitadel_verify_email_message_text" "family_ru" {
  org_id      = zitadel_org.family.id
  language    = "ru"
  title       = "Семейные фотографии"
  pre_header  = "Настройте вход в семейный фотоархив"
  subject     = "Семейные фотографии: настройте вход"
  greeting    = "Здравствуйте, {{.DisplayName}}!"
  text        = "Для этого адреса создан аккаунт семейного фотоархива (photos.mctl.ai). Подтвердите адрес кнопкой ниже или введите код {{.Code}}. Затем выберите Passkeys: вход будет по отпечатку пальца, лицу или PIN-коду устройства, без пароля. Код действует 1 час; если он истёк, запросите новый на странице. Ваш логин: {{.PreferredLoginName}}. Если вы не ждали этого письма, просто проигнорируйте его."
  button_text = "Подтвердить и настроить вход"
  footer_text = "MCTL, auth.mctl.ai"
}

# No password and an unverified e-mail, as for tenant users (tenants.tf).
resource "zitadel_human_user" "family" {
  for_each = local.family_handles

  org_id     = zitadel_org.family.id
  user_name  = sensitive(local.family_users[each.key].email)
  email      = sensitive(local.family_users[each.key].email)
  first_name = sensitive(local.family_users[each.key].first_name)
  last_name  = sensitive(local.family_users[each.key].last_name)
  # Set explicitly: left to the provider, it is computed from the names and
  # printed in clear in the plan.
  display_name       = sensitive("${local.family_users[each.key].first_name} ${local.family_users[each.key].last_name}")
  is_email_verified  = false
  preferred_language = try(local.family_users[each.key].preferred_language, "en")

  depends_on = [
    zitadel_email_provider_smtp.resend_2465,
    zitadel_verify_email_message_text.family_en,
    zitadel_verify_email_message_text.family_ru,
    zitadel_default_invite_user_message_text.en,
    zitadel_default_invite_user_message_text.ru,
  ]

  lifecycle {
    ignore_changes = [is_email_verified]
  }
}

# Only a member whose entry says "photos": true. Membership of the family
# organization alone grants nothing.
resource "zitadel_user_grant" "photos_family" {
  for_each = local.family_photos_handles

  org_id           = zitadel_org.family.id
  user_id          = zitadel_human_user.family[each.key].id
  project_id       = zitadel_project.photos.id
  project_grant_id = zitadel_project_grant.photos_family.id
  role_keys        = [zitadel_project_role.photos_user.role_key]

  depends_on = [zitadel_trigger_actions.photos_verified_email_family]
}

# Admins who opted in, granted in the MCTL organization that owns the project.
# The break-glass mctl-admin is not in platform_admins and gets no grant.
resource "zitadel_user_grant" "photos_admin" {
  for_each = local.photos_admin_user_ids

  org_id     = local.mctl_org_id
  user_id    = each.value
  project_id = zitadel_project.photos.id
  role_keys  = [zitadel_project_role.photos_user.role_key]

  # The MCTL organization's trigger (argocd.tf).
  depends_on = [zitadel_trigger_actions.argocd_groups]

  # One person, one Photos account: Immich binds an account to the first
  # OAuth subject seen for its e-mail address and refuses any other.
  lifecycle {
    precondition {
      condition = nonsensitive(!contains(
        [for handle in local.family_photos_handles : local.family_users[handle].email],
        lower(trimspace(local.platform_admins[each.key].email)),
      ))
      error_message = "Admin ${each.key} has \"photos\": true and so has a family entry with the same e-mail address; keep one of the two."
    }
  }
}
