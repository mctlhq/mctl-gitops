# Immich 4.0.1 links a sign-in to a not yet linked account by e-mail and does
# not check email_verified, and a ZITADEL user can change their own e-mail
# without verifying it: a holder of the Photos grant who set another person's
# address (left unverified) would take that account over. So a token or
# userinfo for the immich client is refused unless the address is verified. The
# claim and the flag come from the same read of the user.
#
# allowed_to_fail = false: a failure refuses the sign-in (fail closed). Scoped
# by client id, so other applications of the organization are unaffected. One
# per organization that can hold the grant: an action only runs for users of
# its own organization. The MCTL trigger is in argocd.tf (one trigger per
# organization and flow holds every action of it).

locals {
  photos_user_orgs = {
    family = zitadel_org.family.id
    MCTL   = local.mctl_org_id
  }
}

resource "zitadel_action" "photos_verified_email" {
  for_each = local.photos_user_orgs

  org_id          = each.value
  name            = "photosVerifiedEmail"
  timeout         = "5s"
  allowed_to_fail = false
  script          = <<-EOT
    function photosVerifiedEmail(ctx, api) {
      if (ctx.v1.application.getClientId() !== '${zitadel_application_oidc.immich.client_id}') {
        return;
      }
      var user = ctx.v1.getUser();
      if (!user || !user.human || user.human.isEmailVerified !== true) {
        throw 'e-mail not verified';
      }
    }
  EOT
}

resource "zitadel_trigger_actions" "photos_verified_email_family" {
  org_id       = zitadel_org.family.id
  flow_type    = "FLOW_TYPE_CUSTOMISE_TOKEN"
  trigger_type = "TRIGGER_TYPE_PRE_USERINFO_CREATION"
  action_ids   = [zitadel_action.photos_verified_email["family"].id]
}
