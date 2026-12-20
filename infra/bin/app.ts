import * as cdk from "aws-cdk-lib";
import { SecretSantaStack } from "../lib/secret-santa-stack";

const app = new cdk.App();

new SecretSantaStack(app, "SecretSantaStack", {
  description: "Secret Santa, Sorted - zero-leak gift exchange (hackathon)",
  env: {
    account: process.env.CDK_DEFAULT_ACCOUNT,
    region: process.env.CDK_DEFAULT_REGION || "ap-south-1",
  },
});
