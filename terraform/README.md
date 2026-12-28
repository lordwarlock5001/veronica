# Veronica on AWS EKS

Deploys the web UI, the five services and MongoDB to EKS, sized for a single user.

```
your IP ──> NLB ──> web-ui (nginx) ──/api──> api-gateway ──> users, model-orchestration, admin, conversations
                                                                   │                    │
                                                               MongoDB (EBS)     Bedrock / Anthropic
```

| Folder | Creates |
|---|---|
| `environments/dev/infra` | VPC, EKS cluster with one node, add-ons, ECR repositories, IAM roles |
| `environments/dev/app` | Kubernetes namespace, secrets, MongoDB, deployments, load balancer |

Not included: GPU nodes and vLLM, so models come from Bedrock or the Anthropic API.

## Prerequisites

Terraform 1.10+, AWS CLI v2 (signed in), Docker (running), kubectl.

## Deploy

```bash
# 1. Infrastructure (takes a while: the EKS control plane is slow to create)
cd terraform/environments/dev/infra
cp terraform.tfvars.example terraform.tfvars   # put your public IP in allowed_cidrs
terraform init
terraform apply

# 2. Images (from the repo root; pass the region if it isn't us-east-1)
scripts/build_and_push.sh v1

# 3. Application
cd terraform/environments/dev/app
cp terraform.tfvars.example terraform.tfvars   # image_tag = "v1"
terraform init
terraform apply                                # prints the URL
```

The load balancer's DNS name can take a few minutes to start resolving.

## First login

1. Open the URL and sign up.
2. Make yourself admin (use your sign-up email, in lower case):

   ```bash
   aws eks update-kubeconfig --region us-east-1 --name veronica-dev
   kubectl -n veronica exec -it mongodb-0 -- sh -c \
     'mongosh -u "$MONGO_INITDB_ROOT_USERNAME" -p "$MONGO_INITDB_ROOT_PASSWORD" --authenticationDatabase admin veronica \
      --eval "db.veronica_users.updateOne({email:\"you@example.com\"},{\$set:{role:\"admin\"}})"'
   ```

3. Log out and back in, open `/admin`, add a model (provider Bedrock, with its region and model id)
   and grant your user access to it. Bedrock may require you to request access to some models first.

## Updating

Push with a new tag (`scripts/build_and_push.sh v2`), set `image_tag = "v2"` and apply `dev/app`.

## Security

- Without `acm_certificate_arn` the app is plain **HTTP**: your password and chats cross the internet
  unencrypted. Restricting `allowed_cidrs` limits who can connect, not who can read the traffic.
  For HTTPS, request an ACM certificate, set the ARN, and point your domain (CNAME) at the load balancer.
  Or keep HTTP off the network and use `kubectl -n veronica port-forward deploy/web-ui 8080:8080`.
- Terraform state is local and contains the JWT secret and database password. Don't commit or share it.
- If your public IP changes, update `allowed_cidrs`, apply `infra`, then apply `app`.

## Cost

You pay while it exists, used or not: the EKS control plane, one `t3.medium`, one load balancer,
public IPv4 addresses and EBS volumes. Expect roughly US$130 a month in us-east-1 (check the AWS
pricing pages), plus model usage.

## Tear down

Destroy `app` first, so Kubernetes removes the load balancer and volume, then `infra`:

```bash
cd terraform/environments/dev/app && terraform destroy
cd ../infra && terraform destroy
```

**This deletes the database, including all accounts and chats.**
