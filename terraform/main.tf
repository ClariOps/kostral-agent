terraform {
  required_providers {
    kind = {
      source  = "tehcyx/kind"
      version = "~> 0.13.0"
    }
  }
}
provider "kind" {}
provider "kubernetes" {
  config_path    = "~/.kube/config"
  config_context = "kind-kind" # Remove this line if you just want to use your active kubectl context
}


resource "kind_cluster" "default" {
  name            = "kind"
  wait_for_ready  = true
  kubeconfig_path = pathexpand("~/.kube/config")
}

output "cluster_context" {
  value = kind_cluster.default.context_name
}

