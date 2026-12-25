# Storage Box for the photo originals of the Immich pilot (namespace photos).
#
# The database, thumbnails and transcoded video stay on Hetzner volumes. Only
# the originals go here, because a volume costs about 18 times more per GB.
# This is the primary storage of those files, NOT a backup: the data sits on
# one host server, and its snapshots sit on the same box.
#
# It is in this root because the hcloud provider and its token are here. The
# volume and its Secret are here too, so that the address and the password
# never pass through Git. The claim and the mount are in GitOps
# (infra-components/data/photos).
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

# Read by the kubelet when it mounts the volume, never by a pod. A new password
# reaches the box and this Secret in one apply, but a mounted share keeps the
# old one: restart the pod after a change.
resource "kubernetes_secret_v1" "photos_storage_box" {
  metadata {
    name      = "photos-storage-box"
    namespace = "photos"
  }

  data = {
    username = hcloud_storage_box_subaccount.photos_immich.username
    password = random_password.photos_storage_box["immich"].result
  }
}

resource "kubernetes_persistent_volume_v1" "photos_upload" {
  metadata {
    name = "photos-upload"
  }

  spec {
    capacity = {
      storage = "1Ti" # informational: nothing enforces it on a share
    }
    # One writer. Nothing enforces that either: the driver has no attach step.
    access_modes                     = ["ReadWriteOnce"]
    persistent_volume_reclaim_policy = "Retain"

    # Only this claim can bind the volume.
    claim_ref {
      namespace = "photos"
      name      = "photos-upload"
    }

    mount_options = [
      # The share has no Unix owners: every file belongs to the user the
      # server runs as.
      "uid=1000",
      "gid=1000",
      "file_mode=0600",
      "dir_mode=0700",
      # Encrypted, and no fallback to an older dialect.
      "vers=3.1.1",
      "seal",
      "noserverino",
      # Hetzner lists copies of 4 GB and more that fail, and names cache=none
      # as the fix. Measure it before files of that size go here.
      "cache=strict",
      # An unreachable box gives an I/O error instead of a hung process.
      "soft",
      "echo_interval=15",
      "nosuid",
      "nodev",
      "noexec",
    ]

    persistent_volume_source {
      csi {
        driver        = "smb.csi.k8s.io"
        volume_handle = "photos-upload"
        # The share of a sub-account is named after its user.
        volume_attributes = {
          source = sensitive("//${hcloud_storage_box_subaccount.photos_immich.server}/${hcloud_storage_box_subaccount.photos_immich.username}")
        }
        node_stage_secret_ref {
          name      = kubernetes_secret_v1.photos_storage_box.metadata[0].name
          namespace = kubernetes_secret_v1.photos_storage_box.metadata[0].namespace
        }
      }
    }
  }
}
