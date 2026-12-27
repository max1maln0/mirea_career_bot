import type { NextRequest } from "next/server";
import { forward } from "../forward";

export const GET = (request: NextRequest) => forward(request, "letters");
export const POST = GET;
