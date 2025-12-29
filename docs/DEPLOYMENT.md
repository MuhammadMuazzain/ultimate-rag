# Deployment Guide

Complete guide for deploying Enterprise Knowledge Assistant to production.

## Table of Contents

1. [Prerequisites](#prerequisites)
2. [Infrastructure Setup](#infrastructure-setup)
3. [Docker Deployment](#docker-deployment)
4. [Kubernetes Deployment](#kubernetes-deployment)
5. [Configuration](#configuration)
6. [Database Setup](#database-setup)
7. [SSL/TLS Configuration](#ssltls-configuration)
8. [Monitoring Setup](#monitoring-setup)
9. [Backup & Recovery](#backup--recovery)
10. [Troubleshooting](#troubleshooting)

## Prerequisites

### Hardware Requirements

**Minimum** (Development):
- CPU: 4 cores
- RAM: 16 GB
- Storage: 100 GB SSD

**Recommended** (Production):
- CPU: 16+ cores
- RAM: 64+ GB
- Storage: 500 GB SSD (NVMe preferred)

### Software Requirements

- Docker 24.0+
- Docker Compose 2.20+
- Kubernetes 1.28+ (for K8s deployment)
- kubectl configured
- Access to Docker registry

### Network Requirements

- Outbound: OpenAI API (api.openai.com:443)
- Inbound: HTTP/HTTPS (80/443)
- Internal: PostgreSQL (5432), Neo4j (7687), Redis (6379)

## Infrastructure Setup

### Cloud Provider Setup

#### AWS
```bash
# Create VPC
aws ec2 create-vpc --cidr-block 10.0.0.0/16

# Create EKS cluster
eksctl create cluster \
  --name knowledge-assistant \
  --region us-east-1 \
  --nodegroup-name standard-workers \
  --node-type m5.2xlarge \
  --nodes 3 \
  --nodes-min 2 \
  --nodes-max 5

# Create EFS for shared storage
aws efs create-file-system \
  --performance-mode generalPurpose \
  --throughput-mode bursting \
  --tags Key=Name,Value=knowledge-assistant-efs
```

#### Azure
```bash
# Create resource group
az group create --name knowledge-assistant-rg --location eastus

# Create AKS cluster
az aks create \
  --resource-group knowledge-assistant-rg \
  --name knowledge-assistant-aks \
  --node-count 3 \
  --node-vm-size Standard_D8s_v3 \
  --enable-managed-identity

# Create Azure Files
az storage account create \
  --name knowledgeassistantstorage \
  --resource-group knowledge-assistant-rg \
  --sku Standard_LRS
```

#### GCP
```bash
# Create GKE cluster
gcloud container clusters create knowledge-assistant \
  --region us-central1 \
  --machine-type n1-standard-8 \
  --num-nodes 3 \
  --enable-autoscaling \
  --min-nodes 2 \
  --max-nodes 5

# Create Filestore
gcloud filestore instances create knowledge-assistant-nfs \
  --zone us-central1-a \
  --tier STANDARD \
  --file-share=name=shared,capacity=1TB \
  --network=name=default
```

## Docker Deployment

### 1. Build Images

```bash
# Build application image
docker build -t knowledge-assistant:latest .

# Tag for registry
docker tag knowledge-assistant:latest your-registry/knowledge-assistant:v1.0.0

# Push to registry
docker push your-registry/knowledge-assistant:v1.0.0
```

### 2. Prepare Environment

```bash
# Create production .env file
cp .env.dev.example .env.prod

# Edit .env.prod with production values
nano .env.prod
```

**Critical Production Settings**:
```bash
# Security
SECRET_KEY=<strong-random-key-minimum-32-chars>
OPENAI_API_KEY=<your-production-openai-key>

# Database
DATABASE_URL=postgresql+asyncpg://user:password@postgres-host:5432/knowledge_assistant
NEO4J_URI=bolt://neo4j-host:7687
NEO4J_PASSWORD=<strong-neo4j-password>

# LDAP
LDAP_SERVER=ldap://your-ldap-server:389
LDAP_BASE_DN=dc=yourcompany,dc=com
LDAP_BIND_DN=cn=service-account,dc=yourcompany,dc=com
LDAP_BIND_PASSWORD=<ldap-service-account-password>

# Disable debug mode
DEBUG=False
ENVIRONMENT=production
```

### 3. Deploy with Docker Compose

```bash
# Start all services
docker-compose -f docker-compose.yml up -d

# Check status
docker-compose ps

# View logs
docker-compose logs -f web

# Initialize database
docker-compose exec web python scripts/init_db.py
```

### 4. Verify Deployment

```bash
# Health check
curl http://localhost:8000/health

# Check Neo4j
curl http://localhost:7474

# Check Flower
curl http://localhost:5555
```

## Kubernetes Deployment

### 1. Create Namespace

```bash
kubectl create namespace knowledge-assistant
kubectl config set-context --current --namespace=knowledge-assistant
```

### 2. Create Secrets

```bash
# Database credentials
kubectl create secret generic knowledge-assistant-secrets \
  --from-literal=database-url=postgresql+asyncpg://user:password@postgres:5432/knowledge_assistant \
  --from-literal=neo4j-password=your-neo4j-password \
  --from-literal=openai-api-key=your-openai-key \
  --from-literal=secret-key=your-secret-key \
  --from-literal=ldap-bind-password=your-ldap-password
```

### 3. Deploy Persistent Volumes

```bash
# Apply PVC manifests
kubectl apply -f k8s/pvc.yaml

# Verify
kubectl get pvc
```

### 4. Deploy Databases

```bash
# PostgreSQL
kubectl apply -f k8s/postgres-deployment.yaml
kubectl apply -f k8s/postgres-service.yaml

# Neo4j
kubectl apply -f k8s/neo4j-deployment.yaml
kubectl apply -f k8s/neo4j-service.yaml

# Redis
kubectl apply -f k8s/redis-deployment.yaml
kubectl apply -f k8s/redis-service.yaml

# Wait for databases to be ready
kubectl wait --for=condition=ready pod -l app=postgres --timeout=300s
kubectl wait --for=condition=ready pod -l app=neo4j --timeout=300s
kubectl wait --for=condition=ready pod -l app=redis --timeout=300s
```

### 5. Deploy Application

```bash
# Application deployment
kubectl apply -f k8s/deployment.yaml

# Services
kubectl apply -f k8s/service.yaml

# Ingress (optional)
kubectl apply -f k8s/ingress.yaml

# Verify deployment
kubectl get deployments
kubectl get pods
kubectl get services
```

### 6. Initialize Database

```bash
# Get pod name
POD_NAME=$(kubectl get pods -l app=knowledge-assistant,component=web -o jsonpath='{.items[0].metadata.name}')

# Initialize database
kubectl exec $POD_NAME -- python scripts/init_db.py
```

### 7. Configure Ingress

```yaml
# k8s/ingress.yaml
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: knowledge-assistant-ingress
  annotations:
    cert-manager.io/cluster-issuer: letsencrypt-prod
    nginx.ingress.kubernetes.io/ssl-redirect: "true"
spec:
  ingressClassName: nginx
  tls:
  - hosts:
    - knowledge.yourcompany.com
    secretName: knowledge-assistant-tls
  rules:
  - host: knowledge.yourcompany.com
    http:
      paths:
      - path: /
        pathType: Prefix
        backend:
          service:
            name: knowledge-assistant-web
            port:
              number: 80
```

### 8. Auto-scaling

```bash
# Horizontal Pod Autoscaler
kubectl apply -f - <<EOF
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: knowledge-assistant-web-hpa
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: knowledge-assistant-web
  minReplicas: 3
  maxReplicas: 10
  metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 70
  - type: Resource
    resource:
      name: memory
      target:
        type: Utilization
        averageUtilization: 80
EOF
```

## Configuration

### Production Checklist

- [ ] Change all default passwords
- [ ] Generate strong SECRET_KEY (32+ characters)
- [ ] Configure production LDAP server
- [ ] Set DEBUG=False
- [ ] Configure production OpenAI API key
- [ ] Set up SSL/TLS certificates
- [ ] Configure firewall rules
- [ ] Set up monitoring alerts
- [ ] Configure backup schedules
- [ ] Set resource limits in K8s
- [ ] Review and test permissions
- [ ] Configure log rotation
- [ ] Set up external log aggregation

### Environment Variables

See `.env.dev.example` for all options. Key production settings:

```bash
# Application
ENVIRONMENT=production
DEBUG=False
LOG_LEVEL=INFO

# API
API_WORKERS=4  # 2-4 per CPU core
ALLOWED_ORIGINS=https://yourapp.com,https://www.yourapp.com

# Security
SECRET_KEY=<generate-with-openssl-rand-base64-32>
ACCESS_TOKEN_EXPIRE_MINUTES=60

# Performance
MAX_FILE_SIZE_MB=100
INGESTION_BATCH_SIZE=50
```

## Database Setup

### PostgreSQL

```sql
-- Create database and user
CREATE DATABASE knowledge_assistant;
CREATE USER ka_user WITH ENCRYPTED PASSWORD 'secure-password';
GRANT ALL PRIVILEGES ON DATABASE knowledge_assistant TO ka_user;

-- Configure for production
ALTER SYSTEM SET max_connections = 200;
ALTER SYSTEM SET shared_buffers = '4GB';
ALTER SYSTEM SET effective_cache_size = '12GB';
ALTER SYSTEM SET work_mem = '32MB';

-- Reload configuration
SELECT pg_reload_conf();
```

### Neo4j

```cypher
// Set initial password
:server change-password

// Configure memory
dbms.memory.heap.initial_size=2G
dbms.memory.heap.max_size=4G
dbms.memory.pagecache.size=2G

// Enable APOC
dbms.security.procedures.unrestricted=apoc.*
```

## SSL/TLS Configuration

### Let's Encrypt with cert-manager

```bash
# Install cert-manager
kubectl apply -f https://github.com/cert-manager/cert-manager/releases/download/v1.13.0/cert-manager.yaml

# Create ClusterIssuer
kubectl apply -f - <<EOF
apiVersion: cert-manager.io/v1
kind: ClusterIssuer
metadata:
  name: letsencrypt-prod
spec:
  acme:
    server: https://acme-v02.api.letsencrypt.org/directory
    email: admin@yourcompany.com
    privateKeySecretRef:
      name: letsencrypt-prod
    solvers:
    - http01:
        ingress:
          class: nginx
EOF
```

### Custom Certificates

```bash
# Create TLS secret
kubectl create secret tls knowledge-assistant-tls \
  --cert=path/to/cert.pem \
  --key=path/to/key.pem
```

## Monitoring Setup

### Prometheus & Grafana

```bash
# Install Prometheus Operator
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm install prometheus prometheus-community/kube-prometheus-stack

# Configure ServiceMonitor
kubectl apply -f - <<EOF
apiVersion: monitoring.coreos.com/v1
kind: ServiceMonitor
metadata:
  name: knowledge-assistant
spec:
  selector:
    matchLabels:
      app: knowledge-assistant
  endpoints:
  - port: http
    path: /metrics
    interval: 30s
EOF
```

### Logging (ELK Stack)

```bash
# Install Elasticsearch
helm repo add elastic https://helm.elastic.co
helm install elasticsearch elastic/elasticsearch

# Install Filebeat
helm install filebeat elastic/filebeat \
  --set daemonset.enabled=true

# Install Kibana
helm install kibana elastic/kibana
```

### Alerting

```yaml
# AlertManager configuration
apiVersion: v1
kind: ConfigMap
metadata:
  name: alertmanager-config
data:
  alertmanager.yml: |
    route:
      receiver: slack
      group_by: ['alertname', 'cluster']
      group_wait: 30s
      group_interval: 5m
      repeat_interval: 12h
    receivers:
    - name: slack
      slack_configs:
      - api_url: 'https://hooks.slack.com/services/YOUR/WEBHOOK/URL'
        channel: '#alerts'
```

## Backup & Recovery

### PostgreSQL Backups

```bash
# Daily backup script
#!/bin/bash
BACKUP_DIR=/backups/postgres
DATE=$(date +%Y%m%d_%H%M%S)

# Full backup
pg_dump -h postgres-host -U ka_user knowledge_assistant | \
  gzip > $BACKUP_DIR/knowledge_assistant_$DATE.sql.gz

# Cleanup old backups (keep 30 days)
find $BACKUP_DIR -name "*.sql.gz" -mtime +30 -delete

# Upload to S3
aws s3 cp $BACKUP_DIR/knowledge_assistant_$DATE.sql.gz \
  s3://your-backup-bucket/postgres/
```

### Neo4j Backups

```bash
# Neo4j backup
neo4j-admin dump --database=neo4j --to=/backups/neo4j/neo4j-$(date +%Y%m%d).dump

# Upload to cloud storage
```

### Vector Database Backups

```bash
# Backup FAISS index and metadata
tar -czf /backups/vector_db_$(date +%Y%m%d).tar.gz data/vector_db/
```

### Restore Procedures

```bash
# Restore PostgreSQL
gunzip -c backup.sql.gz | psql -h postgres-host -U ka_user knowledge_assistant

# Restore Neo4j
neo4j-admin load --database=neo4j --from=/backups/neo4j-20240101.dump

# Restore vector DB
tar -xzf vector_db_20240101.tar.gz -C data/
```

## Troubleshooting

### Pod Not Starting

```bash
# Check pod status
kubectl describe pod <pod-name>

# Check logs
kubectl logs <pod-name>

# Check events
kubectl get events --sort-by=.metadata.creationTimestamp
```

### Database Connection Issues

```bash
# Test PostgreSQL connectivity
kubectl run -it --rm debug --image=postgres:15 --restart=Never -- \
  psql -h postgres -U ka_user -d knowledge_assistant

# Test Neo4j connectivity
kubectl run -it --rm debug --image=neo4j:5.14 --restart=Never -- \
  cypher-shell -a bolt://neo4j:7687 -u neo4j -p password
```

### Performance Issues

```bash
# Check resource usage
kubectl top pods
kubectl top nodes

# Check for throttling
kubectl describe pod <pod-name> | grep -i throttle

# Scale up if needed
kubectl scale deployment knowledge-assistant-web --replicas=5
```

### Memory Issues

```bash
# Increase memory limits
kubectl patch deployment knowledge-assistant-web -p \
  '{"spec":{"template":{"spec":{"containers":[{"name":"web","resources":{"limits":{"memory":"8Gi"}}}]}}}}'
```

## Security Hardening

### Network Policies

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: knowledge-assistant-network-policy
spec:
  podSelector:
    matchLabels:
      app: knowledge-assistant
  policyTypes:
  - Ingress
  - Egress
  ingress:
  - from:
    - podSelector:
        matchLabels:
          app: nginx-ingress
    ports:
    - protocol: TCP
      port: 8000
  egress:
  - to:
    - podSelector:
        matchLabels:
          app: postgres
    ports:
    - protocol: TCP
      port: 5432
  - to:
    - podSelector:
        matchLabels:
          app: neo4j
    ports:
    - protocol: TCP
      port: 7687
```

### Pod Security Policies

```yaml
apiVersion: policy/v1beta1
kind: PodSecurityPolicy
metadata:
  name: knowledge-assistant-psp
spec:
  privileged: false
  allowPrivilegeEscalation: false
  requiredDropCapabilities:
    - ALL
  volumes:
    - 'configMap'
    - 'emptyDir'
    - 'projected'
    - 'secret'
    - 'persistentVolumeClaim'
  runAsUser:
    rule: 'MustRunAsNonRoot'
  seLinux:
    rule: 'RunAsAny'
  fsGroup:
    rule: 'RunAsAny'
```

## Maintenance

### Regular Maintenance Tasks

**Daily**:
- Check application logs for errors
- Monitor resource usage
- Verify backup completion

**Weekly**:
- Review security audit logs
- Check for software updates
- Analyze query performance metrics

**Monthly**:
- Test backup restore procedures
- Review and optimize indexes
- Capacity planning review
- Security patches and updates

### Updating the Application

```bash
# Rolling update
kubectl set image deployment/knowledge-assistant-web \
  web=your-registry/knowledge-assistant:v1.1.0

# Monitor rollout
kubectl rollout status deployment/knowledge-assistant-web

# Rollback if needed
kubectl rollout undo deployment/knowledge-assistant-web
```

## Support & Resources

- Documentation: `docs/`
- Logs: `kubectl logs -f deployment/knowledge-assistant-web`
- Metrics: Prometheus/Grafana dashboards
- Support: your-support-channel

