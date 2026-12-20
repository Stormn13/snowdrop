const REGION = import.meta.env.VITE_AWS_REGION || "ap-south-1";
const CLIENT_ID = import.meta.env.VITE_COGNITO_CLIENT_ID || "";
const ENDPOINT = `https://cognito-idp.${REGION}.amazonaws.com/`;

export interface AuthSession {
  idToken: string;
  accessToken: string;
  refreshToken: string;
  expiresAt: number;
  sub: string;
  email: string;
}

interface CognitoAuthResult {
  IdToken?: string;
  AccessToken?: string;
  RefreshToken?: string;
  ExpiresIn?: number;
}

interface CognitoResponse {
  AuthenticationResult?: CognitoAuthResult;
  UserSub?: string;
  Session?: string;
}

export function decodeJwtPayload(token: string): Record<string, unknown> {
  const parts = token.split(".");
  if (parts.length < 2) return {};
  try {
    const base64 = parts[1].replace(/-/g, "+").replace(/_/g, "/");
    const padded = base64 + "=".repeat((4 - (base64.length % 4)) % 4);
    const binary = atob(padded);
    const json = decodeURIComponent(
      Array.prototype.map
        .call(binary, (c: string) => `%${("00" + c.charCodeAt(0).toString(16)).slice(-2)}`)
        .join(""),
    );
    return JSON.parse(json) as Record<string, unknown>;
  } catch {
    return {};
  }
}

function mapCognitoError(code: string, fallback: string): string {
  switch (code) {
    case "NotAuthorizedException":
      return "Incorrect email or password.";
    case "UserNotFoundException":
      return "Incorrect email or password.";
    case "UserNotConfirmedException":
      return "Your account is not confirmed yet. Enter the verification code sent to your email.";
    case "UsernameExistsException":
      return "An account with this email already exists. Try signing in instead.";
    case "CodeMismatchException":
      return "That verification code does not match. Check the email and try again.";
    case "ExpiredCodeException":
      return "That verification code expired. Request a new code and try again.";
    case "InvalidPasswordException":
      return fallback || "Password must be at least 8 characters with uppercase, lowercase, and a number.";
    case "InvalidParameterException":
      return fallback || "Check the email address and password and try again.";
    case "LimitExceededException":
    case "TooManyRequestsException":
      return "Too many attempts. Wait a minute and try again.";
    case "CodeDeliveryFailureException":
      return "Could not send the verification code. Check the email address and try again.";
    default:
      return fallback || "Authentication failed. Please try again.";
  }
}

async function cognitoCall<T>(action: string, payload: Record<string, unknown>): Promise<T> {
  if (!CLIENT_ID) {
    throw new Error("Sign-in is not configured for this deployment.");
  }
  const response = await fetch(ENDPOINT, {
    method: "POST",
    headers: {
      "Content-Type": "application/x-amz-json-1.1",
      "X-Amz-Target": `AWSCognitoIdentityProviderService.${action}`,
    },
    body: JSON.stringify({ ClientId: CLIENT_ID, ...payload }),
  });
  const text = await response.text();
  let data: Record<string, unknown> = {};
  if (text) {
    try {
      data = JSON.parse(text) as Record<string, unknown>;
    } catch {
      data = {};
    }
  }
  if (!response.ok) {
    const rawType = String(data.__type || "CognitoError");
    const code = rawType.split("#").pop() || rawType;
    throw new Error(mapCognitoError(code, String(data.message || "")));
  }
  return data as T;
}

function buildSession(result: CognitoAuthResult | undefined, previousRefresh?: string): AuthSession {
  if (!result || !result.IdToken) {
    throw new Error("Sign-in did not return a token.");
  }
  const claims = decodeJwtPayload(result.IdToken);
  const expiresIn = Number(result.ExpiresIn || 3600);
  return {
    idToken: result.IdToken,
    accessToken: result.AccessToken || "",
    refreshToken: result.RefreshToken || previousRefresh || "",
    expiresAt: Date.now() + expiresIn * 1000,
    sub: String(claims.sub || ""),
    email: String(claims.email || ""),
  };
}

export async function signInWithPassword(email: string, password: string): Promise<AuthSession> {
  const data = await cognitoCall<CognitoResponse>("InitiateAuth", {
    AuthFlow: "USER_PASSWORD_AUTH",
    AuthParameters: { USERNAME: email, PASSWORD: password },
  });
  return buildSession(data.AuthenticationResult);
}

export async function refreshSession(refreshToken: string): Promise<AuthSession> {
  const data = await cognitoCall<CognitoResponse>("InitiateAuth", {
    AuthFlow: "REFRESH_TOKEN_AUTH",
    AuthParameters: { REFRESH_TOKEN: refreshToken },
  });
  return buildSession(data.AuthenticationResult, refreshToken);
}

export async function signUpWithPassword(email: string, password: string): Promise<void> {
  await cognitoCall<CognitoResponse>("SignUp", {
    Username: email,
    Password: password,
    UserAttributes: [{ Name: "email", Value: email }],
  });
}

export async function confirmSignUp(email: string, code: string): Promise<void> {
  await cognitoCall<CognitoResponse>("ConfirmSignUp", {
    Username: email,
    ConfirmationCode: code,
  });
}

export async function resendConfirmationCode(email: string): Promise<void> {
  await cognitoCall<CognitoResponse>("ResendConfirmationCode", { Username: email });
}
