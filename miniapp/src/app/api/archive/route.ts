import type { NextRequest } from "next/server";
import { forward } from "../forward";

export const GET = (request: NextRequest) => forward(request, "archive");
export const POST = GET;
