# Kagent cluster setup
Unlike a real cluster (`kubeadm`, managed services), `kind` has no command to add nodes to an existing cluster. The node topology is fixed at creation time by the config file. There's no `kind add node`.

As such, we need to describe the node topology before we run anything. The `kind` config is written in `./kind-config.yaml` and should be used when creating the `dev` cluster:
```sh
kind create cluster --name kagent --config kind-config.yaml --image kindest/node:v1.37.0
```
```sh
kubectl cluster-info --context kind-kagent
```

Afterwards, we need to install the kagent layer (which includes agent substrate) on top of our k8s cluster. 
![Kagent on top of substrate and k8s](image.png)

To do so, follod the kagent's 1.0.x installation guide [here](https://kagent.dev/docs/kagent/latest/setup/installation/). Note that you will have to define your own `ModelConfig` if you use OpenAI-compatible model providers like OpenRouter:
```sh
kubectl apply -f - <<EOF
apiVersion: api.kagent.dev/v1alpha3
kind: ModelConfig
metadata:
  name: openrouter-model-config
  namespace: kagent
spec:
  apiKeySecret: kagent-openai
  apiKeySecretKey: OPENAI_API_KEY # This secret should be created if you followed the installation guide correctly and set the env variable OPENAI_API_KEY to your open router api key. In any case, you can create it yourself and name it here. 
  model: openai/gpt-4o-mini
  provider: OpenAI
  stream: true
  openAI:
    baseUrl: https://openrouter.ai/api/v1
    apiFormat: chatCompletions
EOF
```
Then ensure that the `AgentTempalte` you create following the [your first agent](https://kagent.dev/docs/kagent/latest/get-started/your-first-agent/) guide uses this model config instead of the default one. 

Post installation verification:
```sh
yassi@amnesia:/mnt/d/gradproject/zerokagent$ kubectl get pods -A
NAMESPACE                          NAME                                           READY   STATUS      RESTARTS   AGE
ate-system                         ate-api-server-776cd6fb4c-f2jw5                2/2     Running     0          50m
ate-system                         ate-api-server-776cd6fb4c-gsmfn                2/2     Running     0          50m
ate-system                         ate-controller-84d4d99bbb-nv7gv                1/1     Running     0          50m
...Truncated
```
Then forward the `kagent` UI service (to check out the dashboard) to your local machine on any unused port of your liking (here i use `8082`):
```sh
kubectl -n kagent port-forward service/kagent-ui 8082:8080
```

## Deploying the MCP server
First build the image used by the MCP server:
```sh
kmcp build --project-dir outreach-mcp-server -t outreach-mcp-server:latest --kind-load-cluster kagent
```
Deploy it to the cluster:
```sh
kmcp deploy --file outreach-mcp-server/kmcp.yaml --image outreach-mcp-server:latest -n kagent --transport http --port 3000 
```
Then re-apply the `remotemcpserver` kagent CRD:
```sh
kubectl apply -f ./outreach-agent/remotemcpserver.yaml
```

## Patch the Helm release to work with different namespaces
By default, Substrate denies all credential lookups. Its egress gateway can inject a Secret into an actor's outbound request only if the actor's atespace has been granted access to the Secret's namespace. The kagent install grants only the kagent atespace access to the kagent namespace. In otherwords, actors can only read secrets from the kagent namespace. If you deploy agents elsewhere, such as `dev` or `prod`, you have to add a grant for each, even when the Secret is in the agent's own namespace. Otherwise, you get 403s because the gateway is forbidding the actor's request from having access to that secret. The substrate helm values after the kagent installation is shown below:
```sh
yassin@amnesia: helm get values substrate -n ate-system -o yaml
...
credentialProvider:
  namespacePolicies:
  - allowedNamespaces:
    - kagent
    atespace: kagent
...
```
To fix this, simply patch the helm release to include your namespaces. In this repo we have the added namespaces in `substrate-policies.yaml` (here i have the namespaces named `kagent-dev` and `kagent-prod` since we plan to add more agent platforms to this cluster in the future):
```sh
credentialProvider:
  namespacePolicies:
    - atespace: kagent
      allowedNamespaces: [kagent]
    - atespace: kagent-dev
      allowedNamespaces: [kagent-dev]
    - atespace: kagent-prod
      allowedNamespaces: [kagent-prod]
```
Afterwards, run:
```sh
helm upgrade substrate oci://ghcr.io/kagent-dev/substrate/helm/substrate \
  --version 1.0.0 -n ate-system \
  --reuse-values -f substrate-policies.yaml
```
When you deploy kagent CRDs in a namespace, kagent run the actors of the agents in this namespace in an atespace with the same name as the namespace you're deployed in. Sorry for the tongue twister.

# Setting up this repo on your cluster
```sh
git clone https://github.com/n0rbed/kagent-experiments.git
cd kagent-experiments

flux install

kubectl create namespace kagent-dev
kubectl create secret generic kagent-openrouter-key -n kagent-dev \
  --from-literal=OPENROUTER_API_KEY=<your-own-key>

export GITHUB_TOKEN=<your-token>
flux create secret git flux-system \
  --url=https://github.com/n0rbed/kagent-experiments.git \
  --username=git --password=$GITHUB_TOKEN

flux create source git flux-system \
  --url=https://github.com/n0rbed/kagent-experiments.git \
  --branch=main --secret-ref=flux-system --interval=1m

kubectl apply -f clusters/kind/outreach-dev.yaml
flux get kustomizations --watch
```
That's it. 
# References
https://mcvidanagama.medium.com/set-up-a-multi-node-kubernetes-cluster-locally-using-kind-eafd46dd63e5

https://kagent.dev/docs/kagent/latest/setup/installation/

https://www.youtube.com/watch?v=gzga1kARmxI
