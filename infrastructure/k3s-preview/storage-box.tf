# Storage Box for the photo originals of the Immich pilot (namespace photos).
#
# The database, thumbnails and transcoded video stay on Hetzner volumes. Only
# the originals go here, because a volume costs about 18 times more per GB.
# This is the primary storage of those files, NOT a backup: the data sits on
# one host server, and its snapshots sit on the same box.
#
# It is in this root because the hcloud provider and its token are here. The
# box itself has no link to the cluster until a PersistentVolume uses it.
#
# The plan and apply logs are public. `server` and `username` name the Hetzner
# account, and the provider does not mark them sensitive, so wrap every use of
# them in sensitive(). The passwords live only in the state, which already
# holds the cluster's kubeconfig.

resource "random_password" "photos_storage_box" {
  # The main account, which nothing uses, and the account the cluster mounts
  # the share with.
  for_each = toset(["main", "immich"])

  length      = 40
  min_lower   = 1
  min_upper   = 1
  min_numeric = 1
  min_special = 1
  # No comma: it separates the options of a CIFS mount.
  override_special = "-_+"
}

resource "hcloud_storage_box" "photos" {
  name             = "photos"
  storage_box_type = "bx11" # 1 TB
  location         = "fsn1" # the same location as the nodes
  password         = random_password.photos_storage_box["main"].result

  access_settings = {
    samba_enabled        = true
    ssh_enabled          = false
    webdav_enabled       = false
    zfs_enabled          = false
    reachable_externally = false # the nodes are inside the Hetzner network
  }

  # Two locks: Hetzner refuses to delete the box, and OpenTofu refuses to plan
  # it. Removing the box takes a reviewed change to both first.
  delete_protection = true

  labels = {
    app = "photos"
  }

  lifecycle {
    prevent_destroy = true
  }
}

# The cluster signs in with this account, which sees only its own directory.
resource "hcloud_storage_box_subaccount" "photos_immich" {
  storage_box_id = hcloud_storage_box.photos.id
  name           = "immich"
  description    = "Immich originals, mounted by the cluster"
  home_directory = "immich"
  password       = random_password.photos_storage_box["immich"].result

  access_settings = {
    samba_enabled        = true
    ssh_enabled          = false
    webdav_enabled       = false
    reachable_externally = false
    readonly             = false
  }
}
