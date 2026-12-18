variable "project_id" {
  type = string
}

variable "region" {
  type    = string
  default = "us-central1"
}

variable "network" {
  type        = string
  description = "VPC network with a route to the customer's system."
}

variable "connector_cidr" {
  type    = string
  default = "10.8.0.0/28"
}

variable "system_url" {
  type        = string
  description = "Base URL of the customer's system, reachable from the VPC."
}

variable "internal_hosts" {
  type        = list(string)
  description = "Host names Apigee uses for the gateway (apigee/environments/*/targetservers.json)."
}

variable "resource_url" {
  type        = string
  description = "The gateway's public MCP URL behind Apigee; agent tokens must be issued for it."
}

variable "image_tag" {
  type    = string
  default = "latest"
}
