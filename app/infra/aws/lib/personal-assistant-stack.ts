import * as cdk from "aws-cdk-lib";
import * as lightsail from "aws-cdk-lib/aws-lightsail";
import * as s3 from "aws-cdk-lib/aws-s3";
import { Construct } from "constructs";

/** A cost-contained Lightsail Docker host. Runtime credentials are never in this stack. */
export class PersonalAssistantStack extends cdk.Stack {
  constructor(scope: Construct, id: string, props?: cdk.StackProps) {
    super(scope, id, props);

    const backupBucket = new s3.Bucket(this, "BackupBucket", {
      encryption: s3.BucketEncryption.S3_MANAGED,
      versioned: true,
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      enforceSSL: true,
      removalPolicy: cdk.RemovalPolicy.RETAIN,
      autoDeleteObjects: false,
    });

    const instance = new lightsail.CfnInstance(this, "Vps", {
      instanceName: "personal-assistant-vps",
      blueprintId: "ubuntu_24_04",
      bundleId: "small_3_0",
      networking: {
        ports: [
          { fromPort: 80, toPort: 80, protocol: "tcp", accessDirection: "inbound", cidrs: ["0.0.0.0/0"] },
          { fromPort: 443, toPort: 443, protocol: "tcp", accessDirection: "inbound", cidrs: ["0.0.0.0/0"] },
          { fromPort: 22, toPort: 22, protocol: "tcp", accessDirection: "inbound", cidrListAliases: ["lightsail-connect"] },
        ],
      },
      tags: [{ key: "Name", value: "personal-assistant-vps" }],
    });
    const staticIp = new lightsail.CfnStaticIp(this, "StaticIp", {
      staticIpName: "personal-assistant-static-ip",
      attachedTo: instance.ref,
    });

    new cdk.CfnOutput(this, "InstanceName", { value: instance.ref });
    new cdk.CfnOutput(this, "PublicIp", { value: staticIp.attrIpAddress });
    new cdk.CfnOutput(this, "BackupBucketName", { value: backupBucket.bucketName });
  }
}
