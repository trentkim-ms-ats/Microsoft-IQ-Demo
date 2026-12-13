targetScope = 'resourceGroup'

param answerAccountName string
param location string
param accountProperties object
param projectName string = 'iq-track4'
param searchResourceGroup string
param searchName string
param knowledgeBaseName string = 'iq-demo-agent-kb'
param connectionName string = 'iq-demo-native-kb'
param queryUserObjectId string
param operatorObjectId string

// Validation mirrors the final state; guarded Python apply uses a surgical account PATCH.
resource answer 'Microsoft.CognitiveServices/accounts@2025-06-01' = {
  name: answerAccountName
  location: location
  kind: 'AIServices'
  sku: {
    name: 'S0'
  }
  identity: {
    type: 'SystemAssigned'
  }
  properties: union(accountProperties, {
    allowProjectManagement: true
  })
}

resource project 'Microsoft.CognitiveServices/accounts/projects@2025-06-01' = {
  parent: answer
  name: projectName
  location: location
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    displayName: 'Track 4 native KB agent'
  }
}

resource connection 'Microsoft.CognitiveServices/accounts/projects/connections@2025-10-01-preview' = {
  parent: project
  name: connectionName
  properties: {
    // The native preview supports this type; the published Bicep enum still lags.
    #disable-next-line BCP036
    authType: 'ProjectManagedIdentity'
    category: 'RemoteTool'
    target: 'https://${searchName}.search.windows.net/knowledgebases/${knowledgeBaseName}/mcp?api-version=2026-11-01-preview'
    isSharedToAll: false
    audience: 'https://search.azure.com/'
    metadata: {
      ApiType: 'Azure'
    }
  }
}

var queryUserRole = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '53ca6127-db72-4b80-b1b0-d745d6d5456d')
resource queryUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: project
  name: guid(project.id, queryUserObjectId, queryUserRole)
  properties: {
    principalId: queryUserObjectId
    principalType: 'User'
    roleDefinitionId: queryUserRole
  }
}

var authorRole = subscriptionResourceId('Microsoft.Authorization/roleDefinitions', '53ca6127-db72-4b80-b1b0-d745d6d5456d')
resource author 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: project
  name: guid(project.id, operatorObjectId, authorRole)
  properties: {
    principalId: operatorObjectId
    principalType: 'User'
    roleDefinitionId: authorRole
  }
}

module searchReader './track4-search-reader.bicep' = {
  name: 'track4-native-search-reader'
  scope: resourceGroup(searchResourceGroup)
  params: {
    searchName: searchName
    principalId: project.identity.principalId!
  }
}

output projectResourceId string = project.id
output nativeConnectionId string = connection.id
