# Ensure the "test" namespace exists (remove if managed elsewhere)
resource "kubernetes_namespace_v1" "test" {
  metadata {
    name = "test"
  }
}

# 1. ServiceAccount: kostral-agent
resource "kubernetes_service_account_v1" "kostral_agent" {
  metadata {
    name      = "kostral-agent"
    namespace = kubernetes_namespace_v1.test.metadata[0].name
  }
}

# 2. Role: resource-reader (Namespace-scoped)
resource "kubernetes_role_v1" "resource_reader" {
  metadata {
    name      = "resource-reader"
    namespace = kubernetes_namespace_v1.test.metadata[0].name
  }

  rule {
    api_groups = [""]
    resources  = ["services", "pods", "events"]
    verbs      = ["get", "list"]
  }

  rule {
    api_groups = ["discovery.k8s.io"]
    resources  = ["endpointslices"]
    verbs      = ["get", "list"]
  }
}

# 3. RoleBinding: read-resource
resource "kubernetes_role_binding_v1" "read_resource" {
  metadata {
    name      = "read-resource"
    namespace = kubernetes_namespace_v1.test.metadata[0].name
  }

  role_ref {
    api_group = "rbac.authorization.k8s.io"
    kind      = "Role"
    name      = kubernetes_role_v1.resource_reader.metadata[0].name
  }

  subject {
    kind      = "ServiceAccount"
    name      = kubernetes_service_account_v1.kostral_agent.metadata[0].name
    namespace = kubernetes_service_account_v1.kostral_agent.metadata[0].namespace
  }
}

# 4. ClusterRole: node-reader (Cluster-scoped)
resource "kubernetes_cluster_role_v1" "node_reader" {
  metadata {
    name = "node-reader"
  }

  rule {
    api_groups = [""]
    resources  = ["nodes"]
    verbs      = ["list"]
  }
}

# 5. ClusterRoleBinding: read-nodes-global
resource "kubernetes_cluster_role_binding_v1" "read_nodes_global" {
  metadata {
    name = "read-nodes-global"
  }

  role_ref {
    api_group = "rbac.authorization.k8s.io"
    kind      = "ClusterRole"
    name      = kubernetes_cluster_role_v1.node_reader.metadata[0].name
  }

  subject {
    kind      = "ServiceAccount"
    name      = kubernetes_service_account_v1.kostral_agent.metadata[0].name
    namespace = kubernetes_service_account_v1.kostral_agent.metadata[0].namespace
  }
}
