#!/usr/bin/env node
import * as cdk from "aws-cdk-lib";
import { PersonalAssistantStack } from "../lib/personal-assistant-stack.js";

const app = new cdk.App();
new PersonalAssistantStack(app, "PersonalAssistantStack", {
  env: {
    account: process.env.CDK_DEFAULT_ACCOUNT,
    region: process.env.CDK_DEFAULT_REGION,
  },
});
