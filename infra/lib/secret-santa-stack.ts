import * as path from "path";
import * as cdk from "aws-cdk-lib";
import { Construct } from "constructs";
import * as amplify from "aws-cdk-lib/aws-amplify";
import * as apigwv2 from "aws-cdk-lib/aws-apigatewayv2";
import * as apigwv2Authorizers from "aws-cdk-lib/aws-apigatewayv2-authorizers";
import * as apigwv2Integrations from "aws-cdk-lib/aws-apigatewayv2-integrations";
import * as cognito from "aws-cdk-lib/aws-cognito";
import * as dynamodb from "aws-cdk-lib/aws-dynamodb";
import * as lambda from "aws-cdk-lib/aws-lambda";
import * as logs from "aws-cdk-lib/aws-logs";

const SPA_REWRITE_SOURCE =
  "</^[^.]+$|\\.(?!(css|gif|ico|jpg|jpeg|js|png|svg|txt|woff|woff2|ttf|map|json|webp)$)([^.]+$)/>";

export class SecretSantaStack extends cdk.Stack {
  constructor(scope: Construct, id: string, props?: cdk.StackProps) {
    super(scope, id, props);

    // ------------------------------------------------------------ DynamoDB
    const table = new dynamodb.Table(this, "SecretSantaTable", {
      tableName: "secret-santa-main",
      partitionKey: { name: "PK", type: dynamodb.AttributeType.STRING },
      sortKey: { name: "SK", type: dynamodb.AttributeType.STRING },
      billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
      timeToLiveAttribute: "ttl",
      removalPolicy: cdk.RemovalPolicy.RETAIN,
    });

    table.addGlobalSecondaryIndex({
      indexName: "GSI1",
      partitionKey: { name: "GSI1PK", type: dynamodb.AttributeType.STRING },
      sortKey: { name: "GSI1SK", type: dynamodb.AttributeType.STRING },
      projectionType: dynamodb.ProjectionType.KEYS_ONLY,
    });

    // ------------------------------------------------------------ Cognito
    const userPool = new cognito.UserPool(this, "SecretSantaUserPool", {
      userPoolName: "secret-santa-users",
      selfSignUpEnabled: true,
      signInAliases: { email: true },
      autoVerify: { email: true },
      standardAttributes: {
        email: { required: true, mutable: true },
      },
      passwordPolicy: {
        minLength: 8,
        requireLowercase: true,
        requireUppercase: true,
        requireDigits: true,
        requireSymbols: false,
      },
      accountRecovery: cognito.AccountRecovery.EMAIL_ONLY,
      removalPolicy: cdk.RemovalPolicy.RETAIN,
    });

    const userPoolClient = new cognito.CfnUserPoolClient(
      this,
      "SecretSantaWebClient",
      {
        userPoolId: userPool.userPoolId,
        clientName: "secret-santa-web",
        generateSecret: false,
        explicitAuthFlows: [
          "ALLOW_USER_PASSWORD_AUTH",
          "ALLOW_USER_SRP_AUTH",
          "ALLOW_REFRESH_TOKEN_AUTH",
        ],
        accessTokenValidity: 60,
        idTokenValidity: 60,
        refreshTokenValidity: 7,
        tokenValidityUnits: {
          accessToken: "minutes",
          idToken: "minutes",
          refreshToken: "days",
        },
        preventUserExistenceErrors: "ENABLED",
      }
    );

    // ------------------------------------------------------------ Amplify Hosting
    const amplifyApp = new amplify.CfnApp(this, "SecretSantaAmplifyApp", {
      name: "secret-santa-sorted",
      customRules: [
        {
          source: SPA_REWRITE_SOURCE,
          target: "/index.html",
          status: "200",
        },
      ],
    });

    const amplifyBranch = new amplify.CfnBranch(
      this,
      "SecretSantaAmplifyBranch",
      {
        appId: amplifyApp.attrAppId,
        branchName: "main",
        enableAutoBuild: false,
      }
    );

    const amplifyOrigin = `https://${amplifyBranch.branchName}.${amplifyApp.attrDefaultDomain}`;

    // ------------------------------------------------------------ Lambda
    const apiLogGroup = new logs.LogGroup(this, "SecretSantaApiLogs", {
      logGroupName: "/aws/lambda/secret-santa-api",
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });

    const apiFn = new lambda.Function(this, "SecretSantaApiFn", {
      functionName: "secret-santa-api",
      description: "Secret Santa, Sorted - single router Lambda",
      runtime: lambda.Runtime.PYTHON_3_13,
      architecture: lambda.Architecture.ARM_64,
      handler: "handlers.router.handler",
      code: lambda.Code.fromAsset(path.join(__dirname, "../../backend/src"), {
        exclude: ["**/__pycache__/**", "**/*.pyc"],
      }),
      memorySize: 256,
      timeout: cdk.Duration.seconds(15),
      environment: {
        TABLE_NAME: table.tableName,
        COGNITO_USER_POOL_ID: userPool.userPoolId,
        COGNITO_CLIENT_ID: userPoolClient.ref,
        DEMO_TTL_SECONDS: "7200",
        LOG_LEVEL: "INFO",
      },
      logGroup: apiLogGroup,
      tracing: lambda.Tracing.DISABLED,
    });
    table.grantReadWriteData(apiFn);

    // ------------------------------------------------------------ HTTP API
    const httpApi = new apigwv2.HttpApi(this, "SecretSantaHttpApi", {
      apiName: "secret-santa-api",
      description: "Secret Santa, Sorted HTTP API",
      createDefaultStage: false,
      corsPreflight: {
        allowOrigins: ["http://localhost:5173", amplifyOrigin],
        allowHeaders: ["authorization", "content-type", "x-demo-persona"],
        allowMethods: [
          apigwv2.CorsHttpMethod.GET,
          apigwv2.CorsHttpMethod.POST,
          apigwv2.CorsHttpMethod.PUT,
          apigwv2.CorsHttpMethod.DELETE,
          apigwv2.CorsHttpMethod.OPTIONS,
        ],
        maxAge: cdk.Duration.hours(1),
      },
    });

    new apigwv2.CfnStage(this, "SecretSantaStage", {
      apiId: httpApi.apiId,
      stageName: "$default",
      autoDeploy: true,
      defaultRouteSettings: {
        throttlingBurstLimit: 40,
        throttlingRateLimit: 20,
      },
    });

    const jwtAuthorizer = new apigwv2Authorizers.HttpJwtAuthorizer(
      "CognitoAuthorizer",
      `https://cognito-idp.${this.region}.amazonaws.com/${userPool.userPoolId}`,
      {
        jwtAudience: [userPoolClient.ref],
        authorizerName: "cognito-jwt",
        identitySource: ["$request.header.Authorization"],
      }
    );

    const apiIntegration = new apigwv2Integrations.HttpLambdaIntegration(
      "SecretSantaApiIntegration",
      apiFn
    );

    httpApi.addRoutes({
      path: "/v1/{proxy+}",
      methods: [
        apigwv2.HttpMethod.GET,
        apigwv2.HttpMethod.POST,
        apigwv2.HttpMethod.PUT,
        apigwv2.HttpMethod.DELETE,
      ],
      integration: apiIntegration,
      authorizer: jwtAuthorizer,
    });

    httpApi.addRoutes({
      path: "/demo/{proxy+}",
      methods: [
        apigwv2.HttpMethod.GET,
        apigwv2.HttpMethod.POST,
        apigwv2.HttpMethod.PUT,
        apigwv2.HttpMethod.DELETE,
      ],
      integration: apiIntegration,
    });

    // ------------------------------------------------------------ Outputs
    new cdk.CfnOutput(this, "ApiUrl", { value: httpApi.apiEndpoint });
    new cdk.CfnOutput(this, "UserPoolId", { value: userPool.userPoolId });
    new cdk.CfnOutput(this, "UserPoolClientId", {
      value: userPoolClient.ref,
    });
    new cdk.CfnOutput(this, "AmplifyAppId", {
      value: amplifyApp.attrAppId,
    });
    new cdk.CfnOutput(this, "AmplifyBranchName", {
      value: amplifyBranch.branchName,
    });
    new cdk.CfnOutput(this, "AmplifyDefaultDomain", {
      value: amplifyApp.attrDefaultDomain,
    });
    new cdk.CfnOutput(this, "AmplifyOrigin", { value: amplifyOrigin });
    new cdk.CfnOutput(this, "TableName", { value: table.tableName });
  }
}
